import asyncio
import time

import httpx

from config.settings import settings
from adapters.telegram.client import TelegramAdapter
from adapters.whatsapp.linked_device import WhatsAppLinkedAdapter
from core.protocol import Identity, Message, Platform
from database import contacts
from services.commands import handle_command


telegram = TelegramAdapter()
whatsapp = WhatsAppLinkedAdapter()

OWNER = settings.telegram_chat_id
TEST_JID = settings.whatsapp_recipient

ALLOWED_JIDS = {TEST_JID}
START_TIME = int(time.time())


async def reply(chat_id, text):

    await telegram.request(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text
        }
    )


async def process_telegram(message):

    chat = message.get("chat", {})
    chat_id = str(chat.get("id"))
    text = message.get("text", "")

    if chat.get("type") != "private":
        return

    if chat_id != OWNER:
        return

    if message.get("date", 0) < START_TIME:
        return

    if not text.strip():
        return

    async def respond(content):
        await reply(chat_id, content)

    handled = await handle_command(
        chat_id,
        text,
        respond,
        ALLOWED_JIDS
    )

    if handled:
        return

    contact = contacts.active_contact(chat_id)

    if not contact:
        await respond(
            "No active conversation. Use /contacts or /connect."
        )
        return

    jid = contact["whatsapp_jid"]

    if jid not in ALLOWED_JIDS:
        await respond("Contact is not authorized.")
        return

    if len(text) > 3000:
        await respond("Message is too long.")
        return

    outgoing = Message(
        sender=Identity(
            platform=Platform.TELEGRAM,
            identifier=chat_id
        ),
        recipient=Identity(
            platform=Platform.WHATSAPP,
            identifier=jid
        ),
        content=text
    )

    await whatsapp.send_message(outgoing)

    print("[SUCCESS] Telegram -> WhatsApp", flush=True)


async def telegram_loop():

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

                await process_telegram(
                    update.get("message", {})
                )

                offset = update["update_id"] + 1

        except Exception as exc:

            print(
                "[ERROR] Telegram:",
                type(exc).__name__,
                flush=True
            )

            await asyncio.sleep(3)


async def process_whatsapp(message):

    jid = message["sender"]
    text = message["text"]

    if jid not in ALLOWED_JIDS:
        return

    if text.startswith("/accept "):

        code = text.split(maxsplit=1)[1].strip()

        if contacts.approve(jid, code):

            contact = contacts.get_contact(jid)

            contacts.select_contact(
                contact["telegram_id"],
                contact["id"]
            )

            await reply(
                contact["telegram_id"],
                "WhatsApp connection approved!\n"
                "Conversation selected automatically."
            )

            print("[SUCCESS] Contact consent verified", flush=True)

        return

    contact = contacts.get_contact(jid)

    if not contact:
        return

    if contact["telegram_id"] != OWNER:
        return

    if text.strip().lower() == "/disconnect":

        contacts.revoke(
            contact["telegram_id"],
            contact["id"]
        )

        await reply(
            contact["telegram_id"],
            "Your WhatsApp contact revoked consent."
        )

        return

    await reply(
        contact["telegram_id"],
        f'WhatsApp · Contact {contact["id"]}\n\n{text}'
    )

    print("[SUCCESS] WhatsApp -> Telegram", flush=True)


async def whatsapp_loop():

    async with httpx.AsyncClient(timeout=15) as client:

        while True:

            try:
                response = await client.get(
                    "http://127.0.0.1:8001/incoming",
                    headers=whatsapp.headers()
                )

                response.raise_for_status()

                for message in response.json().get("messages", []):

                    await process_whatsapp(message)

                    ack = await client.post(
                        "http://127.0.0.1:8001/incoming/ack",
                        headers=whatsapp.headers(),
                        json={"id": message["id"]}
                    )

                    ack.raise_for_status()

            except Exception as exc:

                print(
                    "[ERROR] WhatsApp:",
                    type(exc).__name__,
                    flush=True
                )

            await asyncio.sleep(2)


async def main():

    if not settings.relay_enabled:
        raise RuntimeError("Relay disabled")

    if not OWNER or not TEST_JID:
        raise RuntimeError("Configuration incomplete")

    health = await whatsapp.healthcheck()

    if not health.get("connected"):
        raise RuntimeError("WhatsApp bridge disconnected")

    await telegram.healthcheck()

    print("=" * 50)
    print("OPENCONNECT CONVERSATION ENGINE")
    print("Contact database initialized")
    print("Consent verification enabled")
    print("Private test mode")
    print("=" * 50)

    await asyncio.gather(
        telegram_loop(),
        whatsapp_loop()
    )


if __name__ == "__main__":

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nOpenConnect stopped.")
