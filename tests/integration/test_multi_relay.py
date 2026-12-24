import time
import pytest

from app.multi_relay import MultiRelay
from app.context import ApplicationContext
from app.session_router import SessionAccessError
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

    def create(owner, identity):

        session = context.sessions.create(owner)

        assert context.sessions.authenticate(
            session, owner, identity
        )

        assert context.consent.grant(
            owner, session, identity
        )

        assert context.active_sessions.select(
            owner, session
        )

        relay.add_route(owner, session)

        return session

    yield relay, create

    context.shutdown()


def test_independent_routes(environment):

    relay, create = environment

    a = create("100", "wa-a")
    b = create("200", "wa-b")

    assert relay.routes == {
        "100": a,
        "200": b
    }


def test_wrong_customer_route_denied(environment):

    relay, create = environment

    a = create("100", "wa-a")

    with pytest.raises(SessionAccessError):

        relay.check_route("200", a)


def test_revoked_consent_denied(environment):

    relay, create = environment

    a = create("100", "wa-a")

    relay.context.consent.revoke("100", a)

    with pytest.raises(SessionAccessError):

        relay.check_route("100", a)


def test_duplicate_owner_denied(environment):

    relay, create = environment

    a = create("100", "wa-a")

    with pytest.raises(ValueError):

        relay.add_route("100", a)


def poll_result():

    return {
        "result": {
            "poll": {
                "id": "poll-a",
                "question": "Choose",
                "options": [
                    {"text": "Yes"},
                    {"text": "No"}
                ]
            }
        }
    }


@pytest.mark.asyncio
async def test_foreign_poll_vote_ignored(environment):

    relay, create = environment

    a = create("100", "wa-a")
    create("200", "wa-b")

    relay.remember_poll(
        "100", a, poll_result()
    )

    async def forbidden(*args, **kwargs):
        pytest.fail("Foreign poll vote routed")

    relay.send = forbidden

    await relay.handle_poll({
        "poll_id": "poll-a",
        "user": {"id": 200},
        "option_ids": [0]
    })


@pytest.mark.asyncio
async def test_poll_vote_routes_to_original_customer(
    environment
):

    relay, create = environment

    a = create("100", "wa-a")

    relay.remember_poll(
        "100", a, poll_result()
    )

    deliveries = []

    async def send(*args, **kwargs):
        deliveries.append(args)

    relay.send = send

    answer = {
        "poll_id": "poll-a",
        "user": {"id": 100},
        "option_ids": [0]
    }

    await relay.handle_poll(answer)
    await relay.handle_poll(answer)

    assert len(deliveries) == 1

    assert deliveries[0][0] == "100"
    assert deliveries[0][1] == a


@pytest.mark.asyncio
async def test_unknown_telegram_user_ignored(environment):

    relay, create = environment

    create("100", "wa-a")

    async def forbidden(*args, **kwargs):
        pytest.fail("Unauthorized Telegram update")

    relay.verify = forbidden

    await relay.handle_update({
        "message": {
            "chat": {
                "id": 999,
                "type": "private"
            },
            "from": {"id": 999},
            "date": int(time.time()),
            "text": "Unauthorized message"
        }
    })


@pytest.mark.asyncio
async def test_group_message_ignored(environment):

    relay, create = environment

    create("100", "wa-a")

    async def forbidden(*args, **kwargs):
        pytest.fail("Group message routed")

    relay.verify = forbidden

    await relay.handle_update({
        "message": {
            "chat": {
                "id": 100,
                "type": "group"
            },
            "from": {"id": 100},
            "date": int(time.time()),
            "text": "Group message"
        }
    })
