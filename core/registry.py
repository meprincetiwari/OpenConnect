from database import conversations
from core.protocol import Identity, Message, Platform


class ConversationRegistry:

    def telegram_message(self, telegram_id, text):

        contact = conversations.get_active_conversation(
            str(telegram_id)
        )

        if not contact:
            raise PermissionError(
                "No approved active conversation"
            )

        return Message(
            sender=Identity(
                platform=Platform.TELEGRAM,
                identifier=str(telegram_id)
            ),
            recipient=Identity(
                platform=Platform.WHATSAPP,
                identifier=contact["whatsapp_jid"]
            ),
            content=text
        )

    def whatsapp_message(self, sender_jid, text):

        contact = conversations.find_whatsapp_conversation(
            sender_jid
        )

        if not contact:
            raise PermissionError(
                "No approved WhatsApp conversation"
            )

        return Message(
            sender=Identity(
                platform=Platform.WHATSAPP,
                identifier=sender_jid
            ),
            recipient=Identity(
                platform=Platform.TELEGRAM,
                identifier=contact["telegram_id"]
            ),
            content=text
        )
