from unittest.mock import AsyncMock

import pytest

from config.settings import settings
from core.gateway import CommunicationGateway
from core.protocol import Identity, Message, Platform


@pytest.fixture
def message():

    return Message(
        sender=Identity(
            platform=Platform.TELEGRAM,
            identifier="123"
        ),
        recipient=Identity(
            platform=Platform.WHATSAPP,
            identifier="456"
        ),
        content="Cross-platform message"
    )


def test_registered_platforms():

    gateway = CommunicationGateway()

    assert set(gateway.platforms()) == {
        "telegram", "whatsapp"
    }


async def test_disabled_relay(message, monkeypatch):

    monkeypatch.setattr(
        settings, "relay_enabled", False
    )

    gateway = CommunicationGateway()

    with pytest.raises(PermissionError):
        await gateway.send(message)


async def test_authorized_routing(message, monkeypatch):

    monkeypatch.setattr(settings, "relay_enabled", True)
    monkeypatch.setattr(settings, "telegram_chat_id", "123")
    monkeypatch.setattr(settings, "whatsapp_recipient", "456")

    gateway = CommunicationGateway()

    adapter = gateway.router.adapters[Platform.WHATSAPP]

    adapter.send_message = AsyncMock(
        return_value={"accepted": True}
    )

    result = await gateway.send(message)

    assert result["accepted"] is True

    adapter.send_message.assert_awaited_once_with(message)


async def test_unauthorized_recipient(message, monkeypatch):

    monkeypatch.setattr(settings, "relay_enabled", True)
    monkeypatch.setattr(settings, "telegram_chat_id", "123")
    monkeypatch.setattr(settings, "whatsapp_recipient", "999")

    gateway = CommunicationGateway()

    with pytest.raises(PermissionError):
        await gateway.send(message)
