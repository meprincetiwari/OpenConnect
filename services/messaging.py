from core.registry import ConversationRegistry


class MessagingService:

    def __init__(self, telegram_adapter, whatsapp_adapter):

        self.telegram = telegram_adapter
        self.whatsapp = whatsapp_adapter

        self.registry = ConversationRegistry()

    async def from_telegram(self, telegram_id, text):

        message = self.registry.telegram_message(
            telegram_id,
            text
        )

        return await self.whatsapp.send_message(message)

    async def from_whatsapp(self, sender_jid, text):

        message = self.registry.whatsapp_message(
            sender_jid,
            text
        )

        return await self.telegram.send_message(message)
