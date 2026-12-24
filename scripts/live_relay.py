import asyncio
import os
import time

import httpx

from adapters.telegram.client import TelegramAdapter
from adapters.whatsapp.linked_device import WhatsAppLinkedAdapter
from config.settings import settings
from core.gateway import gateway
from core.protocol import Identity, Message, Platform


telegram = TelegramAdapter()
whatsapp = WhatsAppLinkedAdapter()

START_TIME = int(time.time())


async def telegram_to_whatsapp():

    offset = 0

    while True:

        try:

            result = await telegram.request(
                "getUpdates",
                {
                    "offset": offset,
                    "timeout": 10,
                    "allowed_updates": ["message"]
                }
            )

            for update in result.get("result", []):

                message = update.get("message", {})
                chat = message.get("chat", {})
                text = message.get("text", "")

                if (
                    chat.get("type") == "private"
                    and str(chat.get("id")) ==
                        settings.telegram_chat_id
                    and message.get("date", 0) >= START_TIME
                    and text.strip()
                    and not text.startswith("/")
                    and len(text) <= 3000
                ):

                    outgoing = Message(
                        sender=Identity(
                            platform=Platform.TELEGRAM,
                            identifier=settings.telegram_chat_id
                        ),
                        recipient=Identity(
                            platform=Platform.WHATSAPP,
                            identifier=settings.whatsapp_recipient
                        ),
                        content=text
                    )

                    await gateway.send(outgoing)

                    print(
                        "[SUCCESS] Telegram -> WhatsApp",
                        flush=True
                    )

                offset = update["update_id"] + 1

        except Exception as exc:

            print(
                "[ERROR] Telegram relay:",
                type(exc).__name__,
                flush=True
            )

            await asyncio.sleep(5)


async def whatsapp_to_telegram():

    async with httpx.AsyncClient(timeout=15) as client:

        while True:

            try:

                response = await client.get(
                    "http://127.0.0.1:8001/incoming",
                    headers=whatsapp.headers()
                )

                response.raise_for_status()

                for message in response.json().get(
                    "messages", []
                ):

                    outgoing = Message(
                        sender=Identity(
                            platform=Platform.WHATSAPP,
                            identifier=message["sender"]
                        ),
                        recipient=Identity(
                            platform=Platform.TELEGRAM,
                            identifier=settings.telegram_chat_id
                        ),
                        content=message["text"]
                    )

                    await gateway.send(outgoing)

                    ack = await client.post(
                        "http://127.0.0.1:8001/incoming/ack",
                        headers=whatsapp.headers(),
                        json={"id": message["id"]}
                    )

                    ack.raise_for_status()

                    print(
                        "[SUCCESS] WhatsApp -> Telegram",
                        flush=True
                    )

            except Exception as exc:

                print(
                    "[ERROR] WhatsApp relay:",
                    type(exc).__name__,
                    flush=True
                )

            await asyncio.sleep(2)


async def main():

    if not settings.relay_enabled:
        raise RuntimeError("RELAY_ENABLED is false")

    if not settings.telegram_chat_id:
        raise RuntimeError("Telegram chat ID missing")

    if not settings.whatsapp_recipient:
        raise RuntimeError("WhatsApp recipient missing")

    health = await whatsapp.healthcheck()

    if not health.get("connected"):
        raise RuntimeError("WhatsApp is disconnected")

    await telegram.healthcheck()

    print("=" * 50)
    print("OPENCONNECT LIVE RELAY STARTED")
    print("Telegram <-> WhatsApp")
    print("Mode: Authorized private test")
    print("=" * 50)

    await asyncio.gather(
        telegram_to_whatsapp(),
        whatsapp_to_telegram()
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nOpenConnect relay stopped.")
