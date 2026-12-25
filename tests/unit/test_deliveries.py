import pytest

from database.production import ProductionDatabase
from database.deliveries import DeliveryRegistry


@pytest.fixture
def registry(tmp_path):

    database = ProductionDatabase(
        tmp_path / "test.db"
    )

    database.initialize()

    registry = DeliveryRegistry(database)
    registry.initialize()

    return registry


def test_reserve_delivery(registry):

    assert registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )


def test_duplicate_reservation_blocked(registry):

    assert registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )

    assert not registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )


def test_independent_customer_deliveries(registry):

    assert registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )

    assert registry.reserve(
        "200", "session-b", "101", "tg_to_wa"
    )


def test_delivery_confirmation(registry):

    registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )

    assert registry.finish(
        "100", "session-a", "101",
        "tg_to_wa", "WA001"
    )

    result = registry.get(
        "100", "session-a", "101", "tg_to_wa"
    )

    assert result["status"] == "delivered"
    assert result["destination_id"] == "WA001"


def test_uncertain_delivery(registry):

    registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )

    registry.uncertain(
        "100", "session-a", "101", "tg_to_wa"
    )

    result = registry.get(
        "100", "session-a", "101", "tg_to_wa"
    )

    assert result["status"] == "uncertain"


def test_uncertain_delivery_not_repeated(registry):

    registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )

    registry.uncertain(
        "100", "session-a", "101", "tg_to_wa"
    )

    assert not registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )


def test_direction_isolation(registry):

    assert registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )

    assert registry.reserve(
        "100", "session-a", "101", "wa_to_tg"
    )


def test_delivery_survives_restart(registry):

    registry.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )

    reopened = DeliveryRegistry(
        ProductionDatabase(registry.database.path)
    )

    reopened.initialize()

    assert not reopened.reserve(
        "100", "session-a", "101", "tg_to_wa"
    )
