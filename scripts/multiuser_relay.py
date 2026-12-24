import asyncio
import time

import httpx

from config.settings import settings
from database import conversations as db
from services.messaging import MessagingService
from adapters.telegram.client import TelegramAdapter
from adapters.whatsapp.linked_device import WhatsAppLinkedAdapter


telegram = TelegramAdapter()
whatsapp = WhatsAppLinkedAdapter()

messaging = MessagingService(telegram, whatsapp)

ALLOWED_USERS = {settings.telegram_chat_id}
ALLOWED_CONTACTS = {settings.whatsapp_recipient}

START_TIME = int(time.time())


async def reply(user_id, text):
    await telegram.request(
        "sendMessage",
        {
            "chat_id": user_id,
            "text": text
        }
    )


async def process_telegram(message):

    chat = message.get("chat", {})
    user_id = str(chat.get("id"))
    text = message.get("text", "").strip()

    if chat.get("type") != "private":
        return

    if user_id not in ALLOWED_USERS:
        return

    if message.get("date", 0) < START_TIME:
        return

    if not text:
        return

    db.register_user(
        user_id,
        chat.get("first_name", "User")
    )

    parts = text.split()
    command = parts[0].lower()

    if command in ("/start", "/help"):

        await reply(
            user_id,
            "Welcome to OpenConnect!\n\n"
            "/connect NUMBER - Connect WhatsApp\n"
            "/contacts - Your connections\n"
            "/chat ID - Select conversation\n"
            "/status - Active conversation\n"
            "/disconnect ID - Remove connection\n"
            "/help - Show commands"
        )

        return

    if command == "/connect":

        if len(parts) != 2:
            await reply(
                user_id,
                "Usage: /connect COUNTRY_CODE_NUMBER"
            )
            return

        try:

            jid = db.normalize_number(parts[1])

            if jid not in ALLOWED_CONTACTS:
                await reply(
                    user_id,
                    "Contact not authorized for private testing."
                )
                return

            request = db.request_connection(
                user_id,
                parts[1]
            )

            await reply(
                user_id,
                "Connection request created.\n\n"
                "Ask your WhatsApp contact to send:\n\n"
                f'/accept {request["approval_code"]}\n\n'
                "Expires in 10 minutes."
            )

        except ValueError as exc:
            await reply(user_id, str(exc))

        return

    if command == "/contacts":

        rows = db.list_conversations(user_id)

        if not rows:
            await reply(user_id, "No connections yet.")
            return

        result = ["Your connections:"]

        for row in rows:

            number = row["whatsapp_jid"].split("@")[0]

            result.append(
                f'{row["id"]}. +{number} - {row["status"]}'
            )

        await reply(user_id, "\n".join(result))
        return

    if command == "/chat":

        if len(parts) != 2 or not parts[1].isdigit():
            await reply(user_id, "Usage: /chat ID")
            return

        selected = db.select_conversation(
            user_id,
            int(parts[1])
        )

        await reply(
            user_id,
            "Conversation selected."
            if selected
            else "Conversation unavailable."
        )

        return

    if command == "/status":

        row = db.get_active_conversation(user_id)

        if row:
            await reply(
                user_id,
                f'Active conversation: {row["id"]}'
            )
        else:
            await reply(
                user_id,
                "No active conversation."
            )

        return

    if command == "/disconnect":

        if len(parts) != 2 or not parts[1].isdigit():
            await reply(
                user_id,
                "Usage: /disconnect ID"
            )
            return

        revoked = db.revoke_connection(
            user_id,
            int(parts[1])
        )

        await reply(
            user_id,
            "Connection revoked."
            if revoked
            else "Conversation unavailable."
        )

        return

    if text.startswith("/"):
        await reply(user_id, "Unknown command.")
        return

    if len(text) > 3000:
        await reply(user_id, "Message too long.")
        return

    contact = db.get_active_conversation(user_id)

    if not contact:
        await reply(user_id, "No approved conversation.")
        return

    if contact["whatsapp_jid"] not in ALLOWED_CONTACTS:
        await reply(user_id, "Contact not authorized.")
        return

    await messaging.from_telegram(user_id, text)

    print(
        "[SUCCESS] Telegram -> WhatsApp",
        flush=True
    )


async def process_whatsapp(message):

    jid = message["sender"]
    text = message["text"].strip()

    if jid not in ALLOWED_CONTACTS:
        return

    if text.startswith("/accept "):

        code = text.split(maxsplit=1)[1].strip()

        if db.approve_connection(jid, code):

            contact = db.find_whatsapp_conversation(jid)

            if contact["telegram_id"] in ALLOWED_USERS:

                await reply(
                    contact["telegram_id"],
                    "Connection approved!\n"
                    "Conversation is now active."
                )

                print(
                    "[SUCCESS] Consent verified",
                    flush=True
                )

        return

    contact = db.find_whatsapp_conversation(jid)

    if not contact:
        return

    user_id = contact["telegram_id"]

    if user_id not in ALLOWED_USERS:
        return

    if text.lower() == "/disconnect":

        db.revoke_connection(
            user_id,
            contact["id"]
        )

        await reply(
            user_id,
            "Your WhatsApp contact disconnected."
        )

        return

    if not text or len(text) > 3000:
        return

    await messaging.from_whatsapp(jid, text)

    print(
        "[SUCCESS] WhatsApp -> Telegram",
        flush=True
    )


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


async def whatsapp_loop():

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

    if not settings.telegram_chat_id:
        raise RuntimeError("Telegram configuration missing")

    if not settings.whatsapp_recipient:
        raise RuntimeError("WhatsApp configuration missing")

    db.initialize()

    await telegram.healthcheck()

    health = await whatsapp.healthcheck()

    if not health.get("connected"):
        raise RuntimeError("WhatsApp disconnected")

    print("=" * 50)
    print("OPENCONNECT MULTI-USER ENGINE")
    print("Database initialized")
    print("Conversation isolation enabled")
    print("Consent verification enabled")
    print("Private allowlisted testing")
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
