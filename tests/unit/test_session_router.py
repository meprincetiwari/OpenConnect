import pytest

from database.production import ProductionDatabase
from database.customer_sessions import SessionRegistry
from database.active_sessions import ActiveSessionRegistry
from app.session_router import (
    SessionRouter,
    SessionAccessError
)
from app.session_manager import SessionManager
from tests.unit.test_session_manager import FakeProcess


@pytest.fixture
def environment(tmp_path):

    database = ProductionDatabase(
        tmp_path / "test.db"
    )

    database.initialize()

    sessions = SessionRegistry(database)
    sessions.initialize()

    active = ActiveSessionRegistry(database)
    active.initialize()

    manager = SessionManager(
        process_factory=FakeProcess
    )

    router = SessionRouter(sessions, manager)

    yield sessions, active, manager, router

    manager.shutdown()


def authenticated(registry, owner, identity):

    session = registry.create(owner)

    assert registry.authenticate(
        session, owner, identity
    )

    return session


def test_authorized_routing(environment):

    sessions, active, manager, router = environment

    session = authenticated(
        sessions, "100", "whatsapp-a"
    )

    worker = manager.start(session)

    assert router.resolve_worker(
        "100", session
    ) is worker


def test_cross_customer_access_denied(environment):

    sessions, active, manager, router = environment

    session = authenticated(
        sessions, "100", "whatsapp-a"
    )

    manager.start(session)

    with pytest.raises(SessionAccessError):

        router.resolve_worker("200", session)


def test_pending_session_denied(environment):

    sessions, active, manager, router = environment

    session = sessions.create("100")

    with pytest.raises(SessionAccessError):

        router.resolve_worker("100", session)


def test_offline_worker_denied(environment):

    sessions, active, manager, router = environment

    session = authenticated(
        sessions, "100", "whatsapp-a"
    )

    with pytest.raises(ConnectionError):

        router.resolve_worker("100", session)


def test_select_active_session(environment):

    sessions, active, manager, router = environment

    session = authenticated(
        sessions, "100", "whatsapp-a"
    )

    assert active.select("100", session)
    assert active.get("100") == session


def test_foreign_session_selection_denied(environment):

    sessions, active, manager, router = environment

    session = authenticated(
        sessions, "100", "whatsapp-a"
    )

    assert not active.select("200", session)
    assert active.get("200") is None


def test_pending_selection_denied(environment):

    sessions, active, manager, router = environment

    session = sessions.create("100")

    assert not active.select("100", session)


def test_switch_customer(environment):

    sessions, active, manager, router = environment

    first = authenticated(
        sessions, "100", "whatsapp-a"
    )

    second = authenticated(
        sessions, "100", "whatsapp-b"
    )

    assert active.select("100", first)
    assert active.select("100", second)

    assert active.get("100") == second


def test_revoked_session_unavailable(environment):

    sessions, active, manager, router = environment

    session = authenticated(
        sessions, "100", "whatsapp-a"
    )

    manager.start(session)
    active.select("100", session)

    assert router.revoke_session("100", session)

    assert active.get("100") is None
    assert manager.get(session) is None

    with pytest.raises(SessionAccessError):

        router.resolve_worker("100", session)


def test_independent_active_sessions(environment):

    sessions, active, manager, router = environment

    first = authenticated(
        sessions, "100", "whatsapp-a"
    )

    second = authenticated(
        sessions, "200", "whatsapp-b"
    )

    active.select("100", first)
    active.select("200", second)

    assert active.get("100") == first
    assert active.get("200") == second


def test_clear_active_session(environment):

    sessions, active, manager, router = environment

    session = authenticated(
        sessions, "100", "whatsapp-a"
    )

    active.select("100", session)
    active.clear("100")

    assert active.get("100") is None


def test_unauthorized_revocation(environment):

    sessions, active, manager, router = environment

    session = authenticated(
        sessions, "100", "whatsapp-a"
    )

    worker = manager.start(session)

    with pytest.raises(SessionAccessError):

        router.revoke_session("200", session)

    assert worker.running
