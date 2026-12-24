from core.protocol import Identity, Message, Platform


def test_message_creation():

    message = Message(
        sender=Identity(
            platform=Platform.TELEGRAM,
            identifier="12345"
        ),
        recipient=Identity(
            platform=Platform.WHATSAPP,
            identifier="919000000000"
        ),
        content="Hello OpenConnect"
    )

    assert message.content == "Hello OpenConnect"
    assert message.message_id
    assert message.sender.platform == Platform.TELEGRAM
    assert message.recipient.platform == Platform.WHATSAPP


def test_unique_message_ids():

    data = {
        "sender": Identity(
            platform=Platform.TELEGRAM,
            identifier="123"
        ),
        "recipient": Identity(
            platform=Platform.WHATSAPP,
            identifier="456"
        ),
        "content": "Test"
    }

    assert Message(**data).message_id != Message(**data).message_id
