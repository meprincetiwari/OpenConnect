import uuid

import httpx
import pytest

from app.session_manager import SessionManager
from app.worker_client import (
    WorkerClient,
    WorkerIdentityError,
    WorkerUnavailableError
)

from tests.unit.test_session_manager import FakeProcess


@pytest.fixture
def manager():

    manager = SessionManager(
        process_factory=FakeProcess
    )

    yield manager

    manager.shutdown()


@pytest.fixture
def worker(manager):
    return manager.start(uuid.uuid4().hex)


def test_independent_worker_tokens(manager):

    a = manager.start(uuid.uuid4().hex)
    b = manager.start(uuid.uuid4().hex)

    assert a.token != b.token


def test_worker_token_in_environment(worker):

    environment = worker.process.options["env"]

    assert environment["BRIDGE_TOKEN"] == worker.token


def test_worker_authorization_header(worker):

    assert worker.headers["Authorization"] == (
        f"Bearer {worker.token}"
    )


def test_worker_token_not_in_repr(worker):

    assert worker.token not in repr(worker)


def test_worker_restart_rotates_token(manager):

    session = uuid.uuid4().hex

    first = manager.start(session)

    first.process.exit_code = 1

    second = manager.start(session)

    assert first.token != second.token


@pytest.mark.asyncio
async def test_verified_worker_identity(worker):

    def handler(request):

        assert request.headers["Authorization"] == (
            f"Bearer {worker.token}"
        )

        return httpx.Response(
            200,
            json={
                "session_id": worker.session_id,
                "connected": True
            }
        )

    client = WorkerClient(
        worker,
        transport=httpx.MockTransport(handler)
    )

    result = await client.ready()

    assert result["connected"]


@pytest.mark.asyncio
async def test_wrong_worker_identity_rejected(worker):

    def handler(request):

        return httpx.Response(
            200,
            json={
                "session_id": "incorrect-session",
                "connected": True
            }
        )

    client = WorkerClient(
        worker,
        transport=httpx.MockTransport(handler)
    )

    with pytest.raises(WorkerIdentityError):

        await client.ready()


@pytest.mark.asyncio
async def test_disconnected_worker_rejected(worker):

    def handler(request):

        return httpx.Response(
            200,
            json={
                "session_id": worker.session_id,
                "connected": False
            }
        )

    client = WorkerClient(
        worker,
        transport=httpx.MockTransport(handler)
    )

    with pytest.raises(WorkerUnavailableError):

        await client.ready()


@pytest.mark.asyncio
async def test_dead_worker_rejected(worker):

    worker.process.exit_code = 1

    client = WorkerClient(worker)

    with pytest.raises(WorkerUnavailableError):

        await client.health()


@pytest.mark.asyncio
async def test_unknown_endpoint_rejected(worker):

    client = WorkerClient(worker)

    with pytest.raises(ValueError):

        await client.request(
            "GET", "/unsupported"
        )


@pytest.mark.asyncio
async def test_authorized_message_delivery(worker):

    def handler(request):

        if request.url.path == "/health":

            return httpx.Response(
                200,
                json={
                    "session_id": worker.session_id,
                    "connected": True
                }
            )

        assert request.url.path == "/send"

        return httpx.Response(
            200,
            json={
                "accepted": True,
                "message_id": "WA001"
            }
        )

    client = WorkerClient(
        worker,
        transport=httpx.MockTransport(handler)
    )

    result = await client.request(
        "POST",
        "/send",
        {"text": "Test message"}
    )

    assert result["accepted"]


@pytest.mark.asyncio
async def test_invalid_token_rejected(worker):

    def handler(request):
        return httpx.Response(401)

    client = WorkerClient(
        worker,
        transport=httpx.MockTransport(handler)
    )

    with pytest.raises(httpx.HTTPStatusError):

        await client.ready()
