from unittest.mock import AsyncMock

import pytest

from database import conversations as db
from core.registry import ConversationRegistry
from services.messaging import MessagingService


USER_A = "10001"
USER_B = "10002"

PHONE_A = "919000000001"
PHONE_B = "919000000002"

JID_A = PHONE_A + "@s.whatsapp.net"
JID_B = PHONE_B + "@s.whatsapp.net"


@pytest.fixture(autouse=True)
def setup_database(tmp_path, monkeypatch):

    monkeypatch.setattr(
        db,
        "DB_PATH",
        tmp_path / "multiuser.db"
    )

    db.initialize()

    db.register_user(USER_A, "Customer A")
    db.register_user(USER_B, "Customer B")


def approve(user, phone):

    request = db.request_connection(user, phone)

    assert db.approve_connection(
        request["whatsapp_jid"],
        request["approval_code"]
    )

    return request


def test_multiple_users_registered():

    from database.users import list_users

    assert len(list_users()) == 2


def test_pending_connection_blocked():

    db.request_connection(USER_A, PHONE_A)

    registry = ConversationRegistry()

    with pytest.raises(PermissionError):
        registry.telegram_message(USER_A, "Hello")


def test_telegram_correct_recipient():

    approve(USER_A, PHONE_A)
    approve(USER_B, PHONE_B)

    registry = ConversationRegistry()

    message_a = registry.telegram_message(
        USER_A, "Message A"
    )

    message_b = registry.telegram_message(
        USER_B, "Message B"
    )

    assert message_a.recipient.identifier == JID_A
    assert message_b.recipient.identifier == JID_B


def test_whatsapp_correct_recipient():

    approve(USER_A, PHONE_A)
    approve(USER_B, PHONE_B)

    registry = ConversationRegistry()

    message_a = registry.whatsapp_message(
        JID_A, "Reply A"
    )

    message_b = registry.whatsapp_message(
        JID_B, "Reply B"
    )

    assert message_a.recipient.identifier == USER_A
    assert message_b.recipient.identifier == USER_B


def test_cross_user_selection_blocked():

    request = approve(USER_A, PHONE_A)

    assert not db.select_conversation(
        USER_B,
        request["conversation_id"]
    )


def test_invalid_consent_blocked():

    request = db.request_connection(USER_A, PHONE_A)

    assert not db.approve_connection(
        request["whatsapp_jid"],
        "invalid-code"
    )


def test_wrong_sender_consent_blocked():

    request = db.request_connection(USER_A, PHONE_A)

    assert not db.approve_connection(
        JID_B,
        request["approval_code"]
    )


def test_replayed_consent_blocked():

    request = approve(USER_A, PHONE_A)

    assert not db.approve_connection(
        JID_A,
        request["approval_code"]
    )


def test_revoked_connection_blocked():

    request = approve(USER_A, PHONE_A)

    db.revoke_connection(
        USER_A,
        request["conversation_id"]
    )

    registry = ConversationRegistry()

    with pytest.raises(PermissionError):
        registry.telegram_message(USER_A, "Hello")

    with pytest.raises(PermissionError):
        registry.whatsapp_message(JID_A, "Reply")


def test_unknown_whatsapp_sender_blocked():

    registry = ConversationRegistry()

    with pytest.raises(PermissionError):
        registry.whatsapp_message(
            JID_B, "Unauthorized message"
        )


def test_duplicate_whatsapp_assignment_blocked():

    approve(USER_A, PHONE_A)

    with pytest.raises(ValueError):
        db.request_connection(USER_B, PHONE_A)


def test_cross_user_revocation_blocked():

    request = approve(USER_A, PHONE_A)

    assert not db.revoke_connection(
        USER_B,
        request["conversation_id"]
    )


def test_multiple_contacts_switching():

    first = approve(USER_A, PHONE_A)
    second = approve(USER_A, PHONE_B)

    assert db.select_conversation(
        USER_A,
        first["conversation_id"]
    )

    registry = ConversationRegistry()

    assert registry.telegram_message(
        USER_A, "First contact"
    ).recipient.identifier == JID_A

    assert db.select_conversation(
        USER_A,
        second["conversation_id"]
    )

    assert registry.telegram_message(
        USER_A, "Second contact"
    ).recipient.identifier == JID_B


async def test_bidirectional_messaging_service():

    approve(USER_A, PHONE_A)

    telegram = AsyncMock()
    whatsapp = AsyncMock()

    service = MessagingService(telegram, whatsapp)

    await service.from_telegram(USER_A, "Hello")
    await service.from_whatsapp(JID_A, "Reply")

    outbound = whatsapp.send_message.call_args.args[0]
    inbound = telegram.send_message.call_args.args[0]

    assert outbound.recipient.identifier == JID_A
    assert inbound.recipient.identifier == USER_A


def test_expired_consent_blocked():

    request = db.request_connection(USER_A, PHONE_A)

    with db.connect() as connection:
        connection.execute("""
            UPDATE conversations
            SET expires_at = 0
        """)

    assert not db.approve_connection(
        JID_A,
        request["approval_code"]
    )
