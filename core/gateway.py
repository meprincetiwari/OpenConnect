from adapters.telegram.client import TelegramAdapter
from adapters.whatsapp.linked_device import WhatsAppLinkedAdapter
from core.protocol import Message
from core.router import MessageRouter
from security.consent import is_authorized


class CommunicationGateway:

    def __init__(self):

        self.router = MessageRouter()

        self.router.register(TelegramAdapter())
        self.router.register(WhatsAppLinkedAdapter())

    async def send(self, message: Message) -> dict:

        if not is_authorized(message):
            raise PermissionError(
                "Communication pair is not authorized"
            )

        return await self.router.route(message)

    def platforms(self) -> list[str]:

        return self.router.available_platforms()


gateway = CommunicationGateway()
