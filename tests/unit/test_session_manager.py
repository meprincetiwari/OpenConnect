import uuid
import pytest

from app.session_manager import SessionManager


class FakeProcess:

    def __init__(self, command, **kwargs):

        self.command = command
        self.options = kwargs
        self.exit_code = None

    def poll(self):
        return self.exit_code

    def terminate(self):
        self.exit_code = 0

    def kill(self):
        self.exit_code = -9

    def wait(self, timeout=None):
        return self.exit_code


@pytest.fixture
def manager():

    manager = SessionManager(
        base_port=8100,
        max_workers=2,
        process_factory=FakeProcess
    )

    yield manager

    manager.shutdown()


def new_id():
    return uuid.uuid4().hex


def test_start_worker(manager):

    session = new_id()

    worker = manager.start(session)

    assert worker.running
    assert worker.port == 8100


def test_independent_worker_ports(manager):

    first = manager.start(new_id())
    second = manager.start(new_id())

    assert first.port != second.port


def test_independent_worker_identity(manager):

    a = new_id()
    b = new_id()

    first = manager.start(a)
    second = manager.start(b)

    assert first.process.options["env"][
        "OPENCONNECT_SESSION_ID"
    ] == a

    assert second.process.options["env"][
        "OPENCONNECT_SESSION_ID"
    ] == b


def test_duplicate_start(manager):

    session = new_id()

    first = manager.start(session)
    second = manager.start(session)

    assert first is second


def test_capacity_limit(manager):

    manager.start(new_id())
    manager.start(new_id())

    with pytest.raises(RuntimeError):
        manager.start(new_id())


def test_invalid_session(manager):

    with pytest.raises(ValueError):
        manager.start("../../private")


def test_stop_isolated_worker(manager):

    a = new_id()
    b = new_id()

    first = manager.start(a)
    second = manager.start(b)

    manager.stop(a)

    assert not first.running
    assert second.running


def test_port_reuse(manager):

    session = new_id()

    first = manager.start(session)

    manager.stop(session)

    second = manager.start(new_id())

    assert first.port == second.port


def test_unknown_worker(manager):

    assert manager.get(new_id()) is None


def test_worker_shutdown(manager):

    first = manager.start(new_id())
    second = manager.start(new_id())

    manager.shutdown()

    assert not first.running
    assert not second.running
    assert manager.status() == []


def test_failed_worker_replacement(manager):

    session = new_id()

    first = manager.start(session)

    first.process.exit_code = 1

    second = manager.start(session)

    assert first is not second
    assert second.running


def test_worker_url(manager):

    worker = manager.start(new_id())

    assert worker.url == "http://127.0.0.1:8100"
