import pytest

from app.context import ApplicationContext
from app.recovery import SessionRecovery
from app.session_manager import SessionManager

from tests.unit.test_session_manager import FakeProcess


@pytest.fixture
def context(tmp_path):

    ctx = ApplicationContext(
        database_path=tmp_path / "test.db",
        manager=SessionManager(
            process_factory=FakeProcess
        )
    )

    yield ctx

    ctx.shutdown()


def test_new_session(context):

    recovery = SessionRecovery(context)

    session, restored = recovery.resolve("100")

    assert restored is False

    assert context.sessions.get(
        session, "100"
    )["status"] == "pending"


def test_existing_session_restored(context):

    recovery = SessionRecovery(context)

    session, _ = recovery.resolve("100")

    context.sessions.authenticate(
        session, "100", "wa-a"
    )

    restored_session, restored = recovery.resolve(
        "100"
    )

    assert restored
    assert restored_session == session


def test_revoked_session_not_restored(context):

    recovery = SessionRecovery(context)

    session, _ = recovery.resolve("100")

    context.sessions.revoke(session, "100")

    replacement, restored = recovery.resolve("100")

    assert not restored
    assert replacement != session


def test_identity_mismatch_blocked(context):

    recovery = SessionRecovery(context)

    session, _ = recovery.resolve("100")

    context.sessions.authenticate(
        session, "100", "wa-a"
    )

    with pytest.raises(PermissionError):

        recovery.bind_identity(
            "100", session, "wa-b", True
        )


def test_shutdown_preserves_identity(context):

    recovery = SessionRecovery(context)

    session, _ = recovery.resolve("100")

    context.sessions.authenticate(
        session, "100", "wa-a"
    )

    context.consent.grant(
        "100", session, "wa-a"
    )

    recovery.suspend("100", session)

    assert not context.consent.has_consent(
        "100", session
    )

    assert context.sessions.get(
        session, "100"
    )["status"] == "authenticated"


def test_multiple_sessions_rejected(context):

    recovery = SessionRecovery(context)

    for identity in ("wa-a", "wa-b"):

        session = context.sessions.create("100")

        context.sessions.authenticate(
            session, "100", identity
        )

    with pytest.raises(RuntimeError):

        recovery.resolve("100")


def test_customer_recovery_isolation(context):

    recovery = SessionRecovery(context)

    a, _ = recovery.resolve("100")
    b, _ = recovery.resolve("200")

    context.sessions.authenticate(a, "100", "wa-a")
    context.sessions.authenticate(b, "200", "wa-b")

    assert recovery.resolve("100") == (a, True)
    assert recovery.resolve("200") == (b, True)


def test_suspend_preserves_message_mappings(context):

    recovery = SessionRecovery(context)

    session, _ = recovery.resolve("100")

    context.sessions.authenticate(
        session, "100", "wa-a"
    )

    registry = context.dispatcher.registry(
        "100", session
    )

    registry.register("WA001", 501)

    recovery.suspend("100", session)

    assert registry.get_telegram_id("WA001") == 501
