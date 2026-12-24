import sqlite3
import pytest

from database.production import ProductionDatabase
from database.customer_sessions import SessionRegistry
from database.message_mappings import MessageRegistry


@pytest.fixture
def registry(tmp_path):

    database = ProductionDatabase(
        tmp_path / "test.db"
    )

    database.initialize()

    registry = SessionRegistry(database)
    registry.initialize()

    return registry


def test_create_session(registry):

    session = registry.create("10001")

    result = registry.get(session, "10001")

    assert result["status"] == "pending"


def test_unique_sessions(registry):

    first = registry.create("10001")
    second = registry.create("10001")

    assert first != second


def test_owner_isolation(registry):

    session = registry.create("10001")

    assert registry.get(session, "10002") is None


def test_authenticate_session(registry):

    session = registry.create("10001")

    assert registry.authenticate(
        session, "10001", "test-whatsapp-a"
    )

    result = registry.get(session, "10001")

    assert result["status"] == "authenticated"


def test_unauthorized_authentication(registry):

    session = registry.create("10001")

    assert not registry.authenticate(
        session, "10002", "test-whatsapp-b"
    )


def test_list_owner_sessions(registry):

    registry.create("10001")
    registry.create("10001")
    registry.create("10002")

    assert len(registry.list_sessions("10001")) == 2
    assert len(registry.list_sessions("10002")) == 1


def test_revoke_session(registry):

    session = registry.create("10001")

    assert registry.revoke(session, "10001")

    result = registry.get(session, "10001")

    assert result["status"] == "revoked"


def test_unauthorized_revocation(registry):

    session = registry.create("10001")

    assert not registry.revoke(session, "10002")


def test_revoked_session_cannot_authenticate(registry):

    session = registry.create("10001")

    registry.revoke(session, "10001")

    assert not registry.authenticate(
        session, "10001", "test-whatsapp-a"
    )


def test_duplicate_authenticated_identity(registry):

    first = registry.create("10001")
    second = registry.create("10002")

    registry.authenticate(
        first, "10001", "same-whatsapp"
    )

    with pytest.raises(sqlite3.IntegrityError):

        registry.authenticate(
            second, "10002", "same-whatsapp"
        )


def test_revocation_clears_only_owned_mappings(registry):

    first = registry.create("10001")
    second = registry.create("10002")

    mapping_a = MessageRegistry(
        registry.database, first, "10001"
    )

    mapping_b = MessageRegistry(
        registry.database, second, "10002"
    )

    mapping_a.register("WA001", 101)
    mapping_b.register("WA002", 201)

    registry.revoke(first, "10001")

    assert mapping_a.get_telegram_id("WA001") is None
    assert mapping_b.get_telegram_id("WA002") == 201


def test_sessions_survive_restart(registry):

    session = registry.create("10001")

    reopened = ProductionDatabase(
        registry.database.path
    )

    reopened.initialize()

    restored = SessionRegistry(reopened)
    restored.initialize()

    assert restored.get(session, "10001") is not None
