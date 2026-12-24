import httpx

from adapters.base import BaseAdapter
from config.settings import settings
from core.protocol import Message, Platform


class TelegramAdapter(BaseAdapter):

    @property
    def platform(self) -> Platform:
        return Platform.TELEGRAM

    async def request(
        self,
        method: str,
        payload: dict
    ) -> dict:

        if not settings.telegram_bot_token:
            raise RuntimeError("Telegram token is missing")

        url = (
            "https://api.telegram.org/bot"
            f"{settings.telegram_bot_token}/{method}"
        )

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, json=payload)

        if response.is_error:
            raise RuntimeError(
                f"Telegram API HTTP {response.status_code}"
            )

        result = response.json()

        if not result.get("ok"):
            raise RuntimeError("Telegram API rejected request")

        return result

    async def send_message(self, message: Message) -> dict:

        return await self.request(
            "sendMessage",
            {
                "chat_id": message.recipient.identifier,
                "text": (
                    f"{message.sender.platform.value} "
                    f"via OpenConnect:\n{message.content}"
                )
            }
        )

    async def healthcheck(self) -> dict:

        return await self.request("getMe", {})
