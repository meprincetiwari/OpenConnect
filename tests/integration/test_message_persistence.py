from database.production import ProductionDatabase
from database.message_mappings import MessageRegistry


def test_message_mapping_survives_service_restart(tmp_path):

    path = tmp_path / "production.db"

    database = ProductionDatabase(path)
    database.initialize()

    registry = MessageRegistry(
        database, "customer_a", "10001"
    )

    registry.register("WA_MESSAGE_001", 501)
    registry.register("WA_MESSAGE_002", 502)

    restarted_database = ProductionDatabase(path)
    restarted_database.initialize()

    restarted_registry = MessageRegistry(
        restarted_database,
        "customer_a",
        "10001"
    )

    assert restarted_registry.get_telegram_id(
        "WA_MESSAGE_001"
    ) == 501

    assert restarted_registry.get_whatsapp_id(
        502
    ) == "WA_MESSAGE_002"


def test_same_message_ids_across_customers(tmp_path):

    database = ProductionDatabase(
        tmp_path / "production.db"
    )

    database.initialize()

    first = MessageRegistry(
        database, "customer_a", "10001"
    )

    second = MessageRegistry(
        database, "customer_b", "10002"
    )

    first.register("SHARED_ID", 501)
    second.register("SHARED_ID", 701)

    assert first.get_telegram_id("SHARED_ID") == 501
    assert second.get_telegram_id("SHARED_ID") == 701
