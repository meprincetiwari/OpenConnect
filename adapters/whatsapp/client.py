import httpx

from adapters.base import BaseAdapter
from config.settings import settings
from core.protocol import Message, Platform


class WhatsAppAdapter(BaseAdapter):

    @property
    def platform(self) -> Platform:
        return Platform.WHATSAPP

    def headers(self) -> dict:

        return {
            "Authorization": (
                f"Bearer {settings.whatsapp_access_token}"
            ),
            "Content-Type": "application/json"
        }

    def endpoint(self) -> str:

        required = (
            settings.whatsapp_access_token,
            settings.whatsapp_phone_number_id,
            settings.whatsapp_graph_version
        )

        if not all(required):
            raise RuntimeError(
                "WhatsApp credentials are incomplete"
            )

        return (
            "https://graph.facebook.com/"
            f"{settings.whatsapp_graph_version}/"
            f"{settings.whatsapp_phone_number_id}"
        )

    async def send_message(self, message: Message) -> dict:

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": message.recipient.identifier,
            "type": "text",
            "text": {
                "body": (
                    f"{message.sender.platform.value} "
                    f"via OpenConnect:\n{message.content}"
                )
            }
        }

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.endpoint()}/messages",
                headers=self.headers(),
                json=payload
            )

        if response.is_error:
            raise RuntimeError(
                f"WhatsApp API HTTP {response.status_code}"
            )

        return response.json()

    async def healthcheck(self) -> dict:

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                self.endpoint(),
                headers=self.headers()
            )

        if response.is_error:
            raise RuntimeError(
                f"WhatsApp API HTTP {response.status_code}"
            )

        return response.json()
