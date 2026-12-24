import pytest

from database.production import ProductionDatabase
from database.customer_sessions import SessionRegistry
from database.active_sessions import ActiveSessionRegistry

from app.session_manager import SessionManager
from app.session_router import (
    SessionRouter,
    SessionAccessError
)
from app.customer_service import CustomerService
from app.worker_client import WorkerIdentityError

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

    identities = {}
    deliveries = []

    class FakeClient:

        def __init__(self, worker):
            self.worker = worker

        async def ready(self):

            return {
                "connected": True,
                "forwarding_approved": True,
                "session_id": self.worker.session_id,
                "whatsapp_identity": identities.get(
                    self.worker.session_id
                )
            }

        async def request(
            self,
            method,
            endpoint,
            payload=None
        ):

            deliveries.append({
                "session": self.worker.session_id,
                "endpoint": endpoint,
                "payload": payload
            })

            return {"accepted": True}

    service = CustomerService(
        sessions,
        active,
        manager,
        router,
        client_factory=FakeClient
    )

    def create_customer(owner, identity):

        session = sessions.create(owner)

        assert sessions.authenticate(
            session,
            owner,
            identity
        )

        identities[session] = identity

        manager.start(session)

        return session

    yield (
        service,
        create_customer,
        identities,
        deliveries
    )

    manager.shutdown()


@pytest.mark.asyncio
async def test_independent_customer_delivery(environment):

    service, create, identities, deliveries = environment

    a = create("100", "whatsapp-a")
    b = create("200", "whatsapp-b")

    await service.select("100", a)
    await service.select("200", b)

    await service.send(
        "100", "/send", {"text": "Hello A"}
    )

    await service.send(
        "200", "/send", {"text": "Hello B"}
    )

    assert deliveries[0]["session"] == a
    assert deliveries[1]["session"] == b


@pytest.mark.asyncio
async def test_cross_customer_selection_denied(environment):

    service, create, identities, deliveries = environment

    session = create("100", "whatsapp-a")

    with pytest.raises(SessionAccessError):

        await service.select("200", session)

    assert deliveries == []


@pytest.mark.asyncio
async def test_wrong_whatsapp_identity_denied(environment):

    service, create, identities, deliveries = environment

    session = create("100", "whatsapp-a")

    identities[session] = "wrong-account"

    with pytest.raises(WorkerIdentityError):

        await service.select("100", session)

    assert deliveries == []


@pytest.mark.asyncio
async def test_switch_customer_delivery(environment):

    service, create, identities, deliveries = environment

    a = create("100", "whatsapp-a")
    b = create("100", "whatsapp-b")

    await service.select("100", a)

    await service.send(
        "100", "/send", {"text": "First"}
    )

    await service.select("100", b)

    await service.send(
        "100", "/send", {"text": "Second"}
    )

    assert deliveries[0]["session"] == a
    assert deliveries[1]["session"] == b


@pytest.mark.asyncio
async def test_send_without_selection(environment):

    service, create, identities, deliveries = environment

    with pytest.raises(SessionAccessError):

        await service.send(
            "100", "/send", {"text": "Test"}
        )

    assert deliveries == []


@pytest.mark.asyncio
async def test_media_routing(environment):

    service, create, identities, deliveries = environment

    session = create("100", "whatsapp-a")

    await service.select("100", session)

    await service.send(
        "100",
        "/send-media",
        {"type": "image"}
    )

    assert deliveries[0]["session"] == session
    assert deliveries[0]["endpoint"] == "/send-media"


@pytest.mark.asyncio
async def test_revoked_customer_blocked(environment):

    service, create, identities, deliveries = environment

    session = create("100", "whatsapp-a")

    await service.select("100", session)

    service.router.revoke_session("100", session)

    with pytest.raises(SessionAccessError):

        await service.send(
            "100", "/send", {"text": "Blocked"}
        )

    assert deliveries == []


@pytest.mark.asyncio
async def test_unauthorized_incoming_access(environment):

    service, create, identities, deliveries = environment

    session = create("100", "whatsapp-a")

    with pytest.raises(SessionAccessError):

        await service.incoming("200", session)

    assert deliveries == []


@pytest.mark.asyncio
async def test_connection_control_routing(environment):

    service, create, identities, deliveries = environment

    session = create("100", "whatsapp-a")

    await service.select("100", session)
    await service.control("100", "connect")

    assert deliveries[0]["session"] == session

    assert deliveries[0]["payload"] == {
        "action": "connect"
    }


@pytest.mark.asyncio
async def test_identity_change_after_selection(environment):

    service, create, identities, deliveries = environment

    session = create("100", "whatsapp-a")

    await service.select("100", session)

    identities[session] = "different-account"

    with pytest.raises(WorkerIdentityError):

        await service.send(
            "100", "/send", {"text": "Blocked"}
        )

    assert deliveries == []
