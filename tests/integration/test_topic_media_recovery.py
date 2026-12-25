# Regression coverage for missing topic metadata and rejected reactions.
import time
from unittest.mock import AsyncMock
import pytest
from app.topic_relay import TopicRelay
from tests.integration.test_topic_routes import setup


def attachment(mid=70, thread=None, owner=100, album=None):
    msg = {"chat": {"id": owner, "type": "private"}, "from": {"id": owner},
           "date": int(time.time()), "message_id": mid, "photo": [{"file_id": "test"}]}
    if thread is not None:
        msg["message_thread_id"] = thread
    if album is not None:
        msg["media_group_id"] = album
    return {"message": msg}

@pytest.mark.asyncio
async def test_missing_topic_requires_explicit_owner_selection(setup):
    _, relay, sessions = setup
    relay.send = AsyncMock()
    await relay.handle_update(attachment())
    relay.send.assert_not_awaited()
    relay.telegram.request.return_value = {"result": {"message_id": 500}}
    await relay.prompt_unrouted_media()
    token, batch = next(iter(relay.pending_media.items()))
    assert set(batch["routes"]) == {21, 22}
    # A different owner cannot select this attachment.
    query = {"id": "q", "from": {"id": 200}, "message": {"message_id": 500, "chat": {"id": 200, "type": "private"}}, "data": f"ocm:{token}:22"}
    await relay.handle_media_choice(query)
    assert token in relay.pending_media
    relay.send.assert_not_awaited()
    relay.verify = AsyncMock()
    relay.handle_update = AsyncMock()
    query["from"]["id"] = 100
    query["message"]["chat"]["id"] = 100
    await relay.handle_media_choice(query)
    assert relay.handle_update.await_args.args[0]["message"]["message_thread_id"] == 22
    assert token not in relay.pending_media
    await relay.handle_media_choice(query)
    assert relay.handle_update.await_count == 1

@pytest.mark.asyncio
async def test_album_one_selection_and_no_unknown_topic_fallback(setup):
    _, relay, _ = setup
    relay.send = AsyncMock()
    await relay.handle_update(attachment(70, album="a"))
    await relay.handle_update(attachment(71, album="a"))
    await relay.handle_update(attachment(72, thread=999))
    assert len(relay.pending_media) == 1
    assert len(next(iter(relay.pending_media.values()))["items"]) == 2
    relay.send.assert_not_awaited()

@pytest.mark.asyncio
async def test_reaction_rejection_does_not_poison_queue(setup, monkeypatch):
    _, relay, sessions = setup
    relay.verify = AsyncMock()
    relay.registry("100", sessions[0]).register("wa-original", 51)
    monkeypatch.setattr("app.topic_relay.apply_reaction", AsyncMock(return_value=False))
    await relay.forward_incoming("100", sessions[0], {"type": "reaction", "target_id": "wa-original", "emoji": "😂", "id": "r1"})

@pytest.mark.asyncio
async def test_direct_topic_attachment_uses_original_media_pipeline(setup, monkeypatch):
    _, relay, sessions = setup
    client = AsyncMock()
    client.health.return_value = {"chat_active": True}
    relay.verify = AsyncMock(return_value=client)
    relay.send = AsyncMock()
    media = {"type": "image", "data": "test"}
    download = AsyncMock(return_value=media)
    monkeypatch.setattr("app.topic_relay.download_media", download)
    monkeypatch.setattr("app.topic_relay.prepare_media", lambda m: m)
    await relay.handle_update(attachment(thread=21))
    download.assert_awaited_once()
    assert relay.send.await_args.args[1:4] == (sessions[0], "/send-media", media)
    assert not relay.pending_media
