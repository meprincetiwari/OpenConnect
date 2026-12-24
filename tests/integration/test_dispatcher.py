import pytest

from database.production import ProductionDatabase
from database.message_mappings import MessageRegistry
from app.dispatcher import MessageDispatcher
from app.session_router import SessionAccessError


class FakeRouter:

    def __init__(self, service):
        self.service = service

    def get_authorized_session(self, owner, session_id):

        if self.service.owners.get(session_id) != owner:
            raise SessionAccessError("Access denied")

        return {"session_id": session_id}


class FakeService:

    def __init__(self):

        self.selected = {
            "100": "session-a",
            "200": "session-b"
        }

        self.owners = {
            "session-a": "100",
            "session-b": "200",
            "session-c": "100"
        }

        self.deliveries = []
        self.router = FakeRouter(self)

    def selected_session(self, owner):

        if owner not in self.selected:
            raise SessionAccessError("No conversation")

        return self.selected[owner]

    async def select(self, owner, session_id):

        self.router.get_authorized_session(
            owner, session_id
        )

        self.selected[owner] = session_id

        return True

    async def verified_client(self, owner, session_id):

        self.router.get_authorized_session(
            owner, session_id
        )

        service = self

        class Client:

            async def request(
                self, method, endpoint, payload
            ):

                service.deliveries.append({
                    "session": session_id,
                    "endpoint": endpoint,
                    "payload": payload
                })

                return {
                    "accepted": True,
                    "message_id": "WA_NEW"
                }

        return Client()


@pytest.fixture
def environment(tmp_path):

    database = ProductionDatabase(
        tmp_path / "test.db"
    )

    database.initialize()

    service = FakeService()

    consent = {
        ("100", "session-a"),
        ("200", "session-b"),
        ("100", "session-c")
    }

    dispatcher = MessageDispatcher(
        database,
        service,
        lambda owner, session: (
            owner, session
        ) in consent
    )

    return dispatcher, service, consent


@pytest.mark.asyncio
async def test_text_dispatch(environment):

    dispatcher, service, consent = environment

    await dispatcher.dispatch(
        "100",
        "/send",
        {"text": "Hello"},
        telegram_message_id=101
    )

    assert service.deliveries[0]["session"] == (
        "session-a"
    )


@pytest.mark.asyncio
async def test_independent_customers(environment):

    dispatcher, service, consent = environment

    await dispatcher.dispatch(
        "100", "/send", {"text": "Hello A"}
    )

    await dispatcher.dispatch(
        "200", "/send", {"text": "Hello B"}
    )

    assert service.deliveries[0]["session"] == "session-a"
    assert service.deliveries[1]["session"] == "session-b"


@pytest.mark.asyncio
async def test_persistent_message_mapping(environment):

    dispatcher, service, consent = environment

    await dispatcher.dispatch(
        "100",
        "/send",
        {"text": "Hello"},
        telegram_message_id=501
    )

    registry = dispatcher.registry(
        "100", "session-a"
    )

    assert registry.get_telegram_id("WA_NEW") == 501


@pytest.mark.asyncio
async def test_quoted_reply_mapping(environment):

    dispatcher, service, consent = environment

    dispatcher.registry(
        "100", "session-a"
    ).register("WA_ORIGINAL", 501)

    await dispatcher.dispatch(
        "100",
        "/send",
        {"text": "Reply"},
        reply_to=501
    )

    assert service.deliveries[0]["payload"][
        "reply_to"
    ] == "WA_ORIGINAL"


@pytest.mark.asyncio
async def test_cross_customer_reply_isolation(environment):

    dispatcher, service, consent = environment

    dispatcher.registry(
        "200", "session-b"
    ).register("PRIVATE_MESSAGE", 501)

    await dispatcher.dispatch(
        "100",
        "/send",
        {"text": "Reply"},
        reply_to=501
    )

    assert "reply_to" not in (
        service.deliveries[0]["payload"]
    )


@pytest.mark.asyncio
async def test_missing_consent_blocks_delivery(environment):

    dispatcher, service, consent = environment

    consent.remove(("100", "session-a"))

    with pytest.raises(SessionAccessError):

        await dispatcher.dispatch(
            "100", "/send", {"text": "Blocked"}
        )

    assert service.deliveries == []


@pytest.mark.asyncio
async def test_media_dispatch(environment):

    dispatcher, service, consent = environment

    await dispatcher.dispatch(
        "100",
        "/send-media",
        {"type": "image"}
    )

    assert service.deliveries[0]["endpoint"] == (
        "/send-media"
    )


@pytest.mark.asyncio
async def test_structured_dispatch(environment):

    dispatcher, service, consent = environment

    await dispatcher.dispatch(
        "100",
        "/send-structured",
        {"type": "location"}
    )

    assert service.deliveries[0]["endpoint"] == (
        "/send-structured"
    )


@pytest.mark.asyncio
async def test_customer_switch(environment):

    dispatcher, service, consent = environment

    await dispatcher.select(
        "100", "session-c"
    )

    await dispatcher.dispatch(
        "100", "/send", {"text": "New customer"}
    )

    assert service.deliveries[0]["session"] == "session-c"


@pytest.mark.asyncio
async def test_stale_selection_blocked(environment):

    dispatcher, service, consent = environment

    await dispatcher.select("100", "session-c")

    with pytest.raises(SessionAccessError):

        await dispatcher.dispatch(
            "100",
            "/send",
            {"text": "Old conversation"},
            session_id="session-a"
        )

    assert service.deliveries == []


@pytest.mark.asyncio
async def test_untrusted_reply_id_removed(environment):

    dispatcher, service, consent = environment

    await dispatcher.dispatch(
        "100",
        "/send",
        {
            "text": "Hello",
            "reply_to": "UNTRUSTED_ID"
        }
    )

    assert "reply_to" not in (
        service.deliveries[0]["payload"]
    )


def test_incoming_reply_resolution(environment):

    dispatcher, service, consent = environment

    dispatcher.registry(
        "100", "session-a"
    ).register("WA001", 101)

    assert dispatcher.resolve_incoming_reply(
        "100", "session-a", "WA001"
    ) == 101
