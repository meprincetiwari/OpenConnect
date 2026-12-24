import asyncio
import json

from adapters.telegram.client import TelegramAdapter
from adapters.whatsapp.client import WhatsAppAdapter
from config.settings import settings


async def check_platform(name, adapter, configured):

    print(f"\n{'=' * 45}")
    print(f"Checking {name}")
    print(f"{'=' * 45}")

    if not configured:
        print("STATUS: CREDENTIALS MISSING")
        return

    try:
        result = await adapter.healthcheck()

        print("STATUS: CONNECTED")
        print(json.dumps(result, indent=2))

    except Exception as exc:
        print("STATUS: FAILED")
        print(type(exc).__name__)


async def main():

    await asyncio.gather(
        check_platform(
            "Telegram",
            TelegramAdapter(),
            bool(settings.telegram_bot_token)
        ),
        check_platform(
            "WhatsApp",
            WhatsAppAdapter(),
            all([
                settings.whatsapp_access_token,
                settings.whatsapp_phone_number_id,
                settings.whatsapp_graph_version
            ])
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
