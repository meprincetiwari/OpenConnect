import pytest

from app.context import ApplicationContext
from app.multi_relay import MultiRelay
from app.supervisor import WorkerSupervisor
from app.session_manager import SessionManager

from tests.unit.test_session_manager import FakeProcess


@pytest.fixture
def environment(tmp_path):

    context = ApplicationContext(
        database_path=tmp_path / "test.db",
        manager=SessionManager(
            process_factory=FakeProcess
        )
    )

    relay = MultiRelay(context)

    session = context.sessions.create("100")

    context.sessions.authenticate(
        session, "100", "wa-a"
    )

    context.consent.grant(
        "100", session, "wa-a"
    )

    context.active_sessions.select(
        "100", session
    )

    relay.add_route("100", session)

    worker = context.manager.start(session)

    supervisor = WorkerSupervisor(
        context,
        relay,
        retry_delay=0
    )

    yield context, supervisor, session, worker

    context.shutdown()


@pytest.mark.asyncio
async def test_healthy_worker_unchanged(environment):

    context, supervisor, session, worker = environment

    await supervisor.check_workers()

    assert context.manager.get(session) is worker


@pytest.mark.asyncio
async def test_crashed_worker_restarted(environment):

    context, supervisor, session, worker = environment

    worker.process.exit_code = 1

    await supervisor.check_workers()

    replacement = context.manager.get(session)

    assert replacement is not worker
    assert replacement.running


@pytest.mark.asyncio
async def test_recovery_revokes_consent(environment):

    context, supervisor, session, worker = environment

    worker.process.exit_code = 1

    await supervisor.check_workers()

    assert not context.consent.has_consent(
        "100", session
    )


@pytest.mark.asyncio
async def test_recovery_rotates_token(environment):

    context, supervisor, session, worker = environment

    worker.process.exit_code = 1

    await supervisor.check_workers()

    assert context.manager.get(session).token != worker.token


@pytest.mark.asyncio
async def test_revoked_session_not_restarted(environment):

    context, supervisor, session, worker = environment

    context.sessions.revoke(session, "100")

    await supervisor.check_workers()

    assert context.manager.get(session) is None


@pytest.mark.asyncio
async def test_retry_limit(environment):

    context, supervisor, session, worker = environment

    for _ in range(3):

        current = context.manager.get(session)
        current.process.exit_code = 1

        await supervisor.check_workers()

    context.manager.get(session).process.exit_code = 1

    await supervisor.check_workers()

    assert context.manager.get(session) is None
