import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.topic_main import await_approval, existing_identity, quarantine_auth, OnboardingFailure

@pytest.mark.asyncio
async def test_logged_out_worker_aborts_approval():
    cancelled = asyncio.Event()
    async def pending(client):
        try:
            await asyncio.sleep(300)
        finally:
            cancelled.set()
    worker = SimpleNamespace(running=True)
    client = SimpleNamespace(health=AsyncMock(return_value={"disconnect_code": 401}))
    with pytest.raises(OnboardingFailure, match="logged out"):
        await asyncio.wait_for(await_approval(worker, client, pending), 2)
    assert cancelled.is_set()

@pytest.mark.asyncio
async def test_dead_worker_aborts_approval():
    worker = SimpleNamespace(running=False)
    client = SimpleNamespace(health=AsyncMock())
    async def pending(client):
        await asyncio.sleep(300)
    with pytest.raises(OnboardingFailure, match="Worker stopped"):
        await asyncio.wait_for(await_approval(worker, client, pending), 2)

@pytest.mark.asyncio
async def test_approval_success():
    worker = SimpleNamespace(running=True)
    client = SimpleNamespace(health=AsyncMock(return_value={"connected": True}))
    async def approved(client):
        return {"whatsapp_identity": "test", "forwarding_approved": True}
    assert (await await_approval(worker, client, approved))["whatsapp_identity"] == "test"

def test_duplicate_detection_is_owner_scoped():
    row = {"session_id": "a", "status": "authenticated", "whatsapp_identity": "wa"}
    sessions = SimpleNamespace(list_sessions=lambda owner: [row] if owner == "100" else [])
    context = SimpleNamespace(sessions=sessions)
    assert existing_identity(context, "100", "wa") == row
    assert existing_identity(context, "200", "wa") is None
    assert existing_identity(context, "100", "other") is None

def test_relink_quarantines_only_selected_credentials(tmp_path, monkeypatch):
    from uuid import uuid4
    monkeypatch.setenv("OPENCONNECT_AUTH_ROOT", str(tmp_path))
    a, b = uuid4().hex, uuid4().hex
    for sid in (a, b):
        (tmp_path / sid).mkdir()
        (tmp_path / sid / "creds.json").write_text(sid)
    target = quarantine_auth(a)
    assert not (tmp_path / a).exists()
    assert (target / "creds.json").read_text() == a
    assert (tmp_path / b / "creds.json").read_text() == b
