import asyncio

from adapters.telegram.client import TelegramAdapter
from config.settings import settings


async def main():

    if not settings.telegram_chat_id:
        raise RuntimeError("TELEGRAM_CHAT_ID is missing")

    adapter = TelegramAdapter()

    result = await adapter.request(
        "sendMessage",
        {
            "chat_id": settings.telegram_chat_id,
            "text": "OpenConnect: Live communication established."
        }
    )

    print("MESSAGE SENT:", result.get("ok"))


if __name__ == "__main__":
    asyncio.run(main())
