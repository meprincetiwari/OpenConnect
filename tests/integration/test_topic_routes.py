import time
from unittest.mock import AsyncMock
import pytest
from app.context import ApplicationContext
from app.topic_relay import TopicRelay
from app.session_router import SessionAccessError
from app.session_manager import SessionManager
from tests.unit.test_session_manager import FakeProcess

@pytest.fixture
def setup(tmp_path):
    ctx = ApplicationContext(database_path=tmp_path / "test.db", manager=SessionManager(process_factory=FakeProcess))
    sessions = []
    for owner, thread, identity in [("100", 21, "wa-a"), ("100", 22, "wa-b"), ("200", 21, "wa-c")]:
        session = ctx.sessions.create(owner)
        assert ctx.sessions.authenticate(session, owner, identity)
        assert ctx.consent.grant(owner, session, identity)
        ctx.topics.register(owner, session, thread, identity)
        sessions.append(session)
    relay = TopicRelay(ctx, ["100", "200"], telegram=AsyncMock())
    relay.routes = {("100", 21): sessions[0], ("100", 22): sessions[1], ("200", 21): sessions[2]}
    yield ctx, relay, sessions
    ctx.shutdown()

def test_same_owner_two_topics(setup):
    ctx, relay, s = setup
    assert ctx.topics.resolve("100", 21) == s[0]
    assert ctx.topics.resolve("100", 22) == s[1]
    assert ctx.topics.resolve("200", 21) == s[2]
    assert ctx.topics.resolve("999", 21) is None

def test_revocation_blocks_topic(setup):
    ctx, relay, s = setup
    ctx.consent.revoke("100", s[0])
    with pytest.raises(SessionAccessError):
        relay.check_route("100", s[0])
    assert relay.check_route("100", s[1]) == 22

@pytest.mark.asyncio
async def test_topic_outgoing_isolated(setup):
    ctx, relay, s = setup
    client = AsyncMock()
    client.health.return_value = {"chat_active": True}
    relay.verify = AsyncMock(return_value=client)
    relay.send = AsyncMock()
    for thread in (21, 22, 99, None):
        await relay.handle_update({"message": {"chat": {"id": 100, "type": "private"}, "from": {"id": 100}, "date": int(time.time()), "message_id": 45, "message_thread_id": thread, "text": "hello"}})
    assert [call.args[1] for call in relay.send.await_args_list] == s[:2]

@pytest.mark.asyncio
async def test_incoming_text_topic(setup):
    ctx, relay, s = setup
    relay.verify = AsyncMock()
    relay.telegram.request.return_value = {"ok": True, "result": {"message_id": 51, "message_thread_id": 22}}
    await relay.forward_incoming("100", s[1], {"id": "WA1", "type": "message", "text": "hello"})
    assert relay.telegram.request.await_args.args[1]["message_thread_id"] == 22
    assert relay.registry("100", s[1]).get_telegram_id("WA1") == 51
    assert relay.registry("100", s[0]).get_telegram_id("WA1") is None

@pytest.mark.asyncio
async def test_incoming_wrong_topic_rejected(setup):
    ctx, relay, s = setup
    relay.verify = AsyncMock()
    relay.telegram.request.return_value = {"ok": True, "result": {"message_id": 51, "message_thread_id": 21}}
    with pytest.raises(RuntimeError):
        await relay.forward_incoming("100", s[1], {"id": "WA1", "type": "message", "text": "hello"})
    assert relay.registry("100", s[1]).get_telegram_id("WA1") is None

@pytest.mark.asyncio
async def test_poll_bound_to_original_topic(setup):
    ctx, relay, s = setup
    relay.send = AsyncMock()
    relay.remember_poll("100", s[1], {"result": {"poll": {"id": "p", "question": "Q", "options": [{"text": "Yes"}]}}})
    await relay.handle_poll({"user": {"id": 100}, "poll_id": "p", "option_ids": [0]})
    assert relay.send.await_args.args[1] == s[1]
