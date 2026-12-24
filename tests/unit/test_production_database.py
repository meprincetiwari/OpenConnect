import pytest

from database.production import ProductionDatabase
from database.message_mappings import MessageRegistry


@pytest.fixture
def database(tmp_path):

    db = ProductionDatabase(
        tmp_path / "test.db"
    )

    db.initialize()

    return db


def test_register_mapping(database):

    registry = MessageRegistry(database, "A", "100")

    registry.register("WA001", 101)

    assert registry.get_telegram_id("WA001") == 101


def test_reverse_mapping(database):

    registry = MessageRegistry(database, "A", "100")

    registry.register("WA001", 101)

    assert registry.get_whatsapp_id(101) == "WA001"


def test_missing_mapping(database):

    registry = MessageRegistry(database, "A", "100")

    assert registry.get_telegram_id("unknown") is None


def test_persistence_after_restart(database):

    first = MessageRegistry(database, "A", "100")

    first.register("WA001", 101)

    reopened = ProductionDatabase(database.path)
    reopened.initialize()

    second = MessageRegistry(reopened, "A", "100")

    assert second.get_telegram_id("WA001") == 101


def test_customer_isolation(database):

    a = MessageRegistry(database, "A", "100")
    b = MessageRegistry(database, "B", "200")

    a.register("WA001", 101)

    assert b.get_telegram_id("WA001") is None


def test_chat_isolation(database):

    a = MessageRegistry(database, "A", "100")
    b = MessageRegistry(database, "A", "200")

    a.register("WA001", 101)

    assert b.get_telegram_id("WA001") is None


def test_duplicate_mapping(database):

    registry = MessageRegistry(database, "A", "100")

    registry.register("WA001", 101)
    registry.register("WA001", 101)

    with database.connection() as connection:

        count = connection.execute(
            "SELECT COUNT(*) FROM message_mappings"
        ).fetchone()[0]

    assert count == 1


def test_clear_isolated_session(database):

    a = MessageRegistry(database, "A", "100")
    b = MessageRegistry(database, "B", "200")

    a.register("WA001", 101)
    b.register("WA002", 201)

    a.clear()

    assert a.get_telegram_id("WA001") is None
    assert b.get_telegram_id("WA002") == 201


def test_mapping_update(database):

    registry = MessageRegistry(database, "A", "100")

    registry.register("WA001", 101)
    registry.register("WA001", 102)

    assert registry.get_telegram_id("WA001") == 102


def test_database_reinitialization(database):

    registry = MessageRegistry(database, "A", "100")

    registry.register("WA001", 101)

    database.initialize()

    assert registry.get_telegram_id("WA001") == 101
