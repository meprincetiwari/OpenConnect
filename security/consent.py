from config.settings import settings
from core.protocol import Message, Platform


def is_authorized(message: Message) -> bool:

    if not settings.relay_enabled:
        return False

    telegram = settings.telegram_chat_id
    whatsapp = settings.whatsapp_recipient

    if not telegram or not whatsapp:
        return False

    approved = {
        (Platform.TELEGRAM, telegram),
        (Platform.WHATSAPP, whatsapp)
    }

    sender = (
        message.sender.platform,
        message.sender.identifier
    )

    recipient = (
        message.recipient.platform,
        message.recipient.identifier
    )

    return (
        sender in approved
        and recipient in approved
        and sender != recipient
    )
