import os

import httpx
from dotenv import load_dotenv

from adapters.base import BaseAdapter
from core.protocol import Message, Platform

load_dotenv()


class WhatsAppLinkedAdapter(BaseAdapter):

    @property
    def platform(self) -> Platform:
        return Platform.WHATSAPP

    def headers(self) -> dict:
        return {
            "Authorization": (
                "Bearer " +
                os.environ["WHATSAPP_BRIDGE_TOKEN"]
            )
        }

    def base_url(self) -> str:
        return "http://127.0.0.1:8001"

    async def healthcheck(self) -> dict:

        async with httpx.AsyncClient(timeout=15) as client:

            response = await client.get(
                f"{self.base_url()}/health",
                headers=self.headers()
            )

            response.raise_for_status()

            return response.json()

    async def send_message(self, message: Message) -> dict:

        payload = {
            "recipient": message.recipient.identifier,
            "text": (
                f"{message.sender.platform.value} "
                f"via OpenConnect:\n"
                f"{message.content}"
            )
        }

        async with httpx.AsyncClient(timeout=30) as client:

            response = await client.post(
                f"{self.base_url()}/send",
                headers=self.headers(),
                json=payload
            )

            response.raise_for_status()

            return response.json()
