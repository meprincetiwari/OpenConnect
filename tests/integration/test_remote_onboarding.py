import pytest
from app.remote_onboarding import split_phone, phone_identity, remote_approval, RemoteOnboardingError
from types import SimpleNamespace
from unittest.mock import AsyncMock


def test_split_phone():
    assert split_phone("Family Name +919876543210") == ("Family Name", "919876543210")
    assert split_phone("Family Name") == ("Family Name", None)
    assert split_phone("+919876543210") == ("", "919876543210")
    with pytest.raises(ValueError):
        split_phone("Family +123")


def test_phone_identity():
    assert phone_identity("919876543210", "919876543210@s.whatsapp.net")
    assert not phone_identity("919876543210", "919876543210@lid")
    assert not phone_identity("919876543210", "919876543211@s.whatsapp.net")


@pytest.mark.asyncio
async def test_remote_approved_identity():
    health = {"connected": True, "whatsapp_identity": "919876543210@s.whatsapp.net", "forwarding_approved": True, "mode": "private-group"}
    client = SimpleNamespace(worker=SimpleNamespace(running=True), health=AsyncMock(return_value=health))
    assert await remote_approval(client, phone="919876543210") == health


@pytest.mark.asyncio
async def test_remote_wrong_identity_fails_even_if_approved():
    client = SimpleNamespace(worker=SimpleNamespace(running=True), health=AsyncMock(return_value={"connected": True, "whatsapp_identity": "other@s.whatsapp.net", "forwarding_approved": True}))
    with pytest.raises(RemoteOnboardingError):
        await remote_approval(client, phone="919876543210")


@pytest.mark.asyncio
async def test_remote_logged_out():
    client = SimpleNamespace(worker=SimpleNamespace(running=True), health=AsyncMock(return_value={"disconnect_code": 401}))
    with pytest.raises(RemoteOnboardingError):
        await remote_approval(client, expected_identity="919876543210@s.whatsapp.net")


@pytest.mark.asyncio
async def test_remote_rejects_self_chat_approval():
    client = SimpleNamespace(worker=SimpleNamespace(running=True), health=AsyncMock(return_value={"connected": True, "whatsapp_identity": "919876543210@s.whatsapp.net", "forwarding_approved": True, "mode": "self-chat-experiment"}))
    with pytest.raises(RemoteOnboardingError):
        await remote_approval(client, phone="919876543210")
