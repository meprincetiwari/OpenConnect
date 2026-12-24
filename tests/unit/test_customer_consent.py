import pytest

from app.context import ApplicationContext
from app.session_manager import SessionManager
from app.session_router import SessionAccessError

from tests.unit.test_session_manager import FakeProcess


@pytest.fixture
def context(tmp_path):

    manager = SessionManager(
        process_factory=FakeProcess
    )

    ctx = ApplicationContext(
        database_path=tmp_path / "test.db",
        manager=manager
    )

    yield ctx

    ctx.shutdown()


def create_customer(context, owner="100", identity="wa-a"):

    session = context.sessions.create(owner)

    assert context.sessions.authenticate(
        session, owner, identity
    )

    return session


def test_default_consent_denied(context):

    session = create_customer(context)

    assert not context.consent.has_consent(
        "100", session
    )


def test_explicit_consent(context):

    session = create_customer(context)

    assert context.consent.grant(
        "100", session, "wa-a"
    )

    assert context.consent.has_consent(
        "100", session
    )


def test_wrong_identity_denied(context):

    session = create_customer(context)

    assert not context.consent.grant(
        "100", session, "wa-b"
    )


def test_wrong_owner_denied(context):

    session = create_customer(context)

    assert not context.consent.grant(
        "200", session, "wa-a"
    )


def test_pending_session_denied(context):

    session = context.sessions.create("100")

    assert not context.consent.grant(
        "100", session, "wa-a"
    )


def test_consent_revocation(context):

    session = create_customer(context)

    context.consent.grant(
        "100", session, "wa-a"
    )

    assert context.consent.revoke(
        "100", session
    )

    assert not context.consent.has_consent(
        "100", session
    )


def test_unauthorized_consent_revocation(context):

    session = create_customer(context)

    context.consent.grant(
        "100", session, "wa-a"
    )

    assert not context.consent.revoke(
        "200", session
    )

    assert context.consent.has_consent(
        "100", session
    )


def test_revoked_session_invalidates_consent(context):

    session = create_customer(context)

    context.consent.grant(
        "100", session, "wa-a"
    )

    context.sessions.revoke(
        session, "100"
    )

    assert not context.consent.has_consent(
        "100", session
    )


def test_customer_consent_isolation(context):

    a = create_customer(context, "100", "wa-a")
    b = create_customer(context, "200", "wa-b")

    context.consent.grant(
        "100", a, "wa-a"
    )

    assert context.consent.has_consent("100", a)
    assert not context.consent.has_consent("200", b)
    assert not context.consent.has_consent("200", a)


def test_consent_survives_restart(context):

    session = create_customer(context)

    context.consent.grant(
        "100", session, "wa-a"
    )

    reopened = ApplicationContext(
        database_path=context.database.path
    )

    try:

        assert reopened.consent.has_consent(
            "100", session
        )

    finally:

        reopened.shutdown()


def test_dispatcher_blocks_missing_consent(context):

    session = create_customer(context)

    with pytest.raises(SessionAccessError):

        context.dispatcher.check_consent(
            "100", session
        )


def test_dispatcher_accepts_valid_consent(context):

    session = create_customer(context)

    context.consent.grant(
        "100", session, "wa-a"
    )

    context.dispatcher.check_consent(
        "100", session
    )
