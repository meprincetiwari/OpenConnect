from services.media.reactions import apply_reaction
import asyncio
import time

import httpx

from database.production import database
from database.message_mappings import MessageRegistry
from config.runtime import runtime

from services.media.polls import (
    remember_poll,
    poll_response,
    format_vote,
    clear_polls
)

from services.media.structured import (
    extract_structured,
    upload_structured
)

from services.media.telegram_media import (
    download_media,
    upload_media
)

from services.media.converter import prepare_media

from dotenv import dotenv_values
from config.settings import settings
from adapters.telegram.client import TelegramAdapter


config = dotenv_values("bridges/whatsapp/.env")

TOKEN = config["BRIDGE_TOKEN"]

BASE_URL = runtime.bridge_url

HEADERS = {
    "Authorization": f"Bearer {TOKEN}"
}

telegram = TelegramAdapter()

OWNER = settings.telegram_chat_id

SESSION_ID = "customer_a"

database.initialize()

registry = MessageRegistry(
    database,
    SESSION_ID,
    OWNER
)


def register_message(whatsapp_id, telegram_id):
    registry.register(whatsapp_id, telegram_id)


def register_result(whatsapp_id, result):

    if not isinstance(result, dict):
        return

    message = result.get("result", result)

    if isinstance(message, dict):
        registry.register(
            whatsapp_id,
            message.get("message_id")
        )


def telegram_message_id(whatsapp_id):
    return registry.get_telegram_id(whatsapp_id)


def whatsapp_message_id(telegram_id):
    return registry.get_whatsapp_id(telegram_id)


def clear_messages():
    # Temporary conversation disconnection must not
    # destroy historical message mappings.
    pass

START_TIME = int(time.time())


async def telegram_loop():

    offset = 0

    async with httpx.AsyncClient(
        timeout=30,
        headers=HEADERS
    ) as client:

        while True:

            try:

                updates = await telegram.request(
                    "getUpdates",
                    {
                        "offset": offset,
                        "timeout": 10,
                        "allowed_updates": ["message", "poll_answer"]
                    }
                )

                for update in updates.get("result", []):

                    answer = update.get("poll_answer")

                    if answer:

                        if str(answer.get("user", {}).get("id")) == OWNER:

                            health = await client.get(
                                f"{BASE_URL}/health"
                            )

                            health.raise_for_status()

                            if health.json().get("chat_active"):

                                text = poll_response(answer)

                                if text:

                                    response = await client.post(
                                        f"{BASE_URL}/send",
                                        json={"text": text}
                                    )

                                    response.raise_for_status()

                                    print(
                                        "[SUCCESS] Telegram poll response -> WhatsApp",
                                        flush=True
                                    )

                        offset = update["update_id"] + 1
                        continue

                    message = update.get("message", {})
                    chat = message.get("chat", {})
                    text = message.get("text", "")

                    authorized = (
                        chat.get("type") == "private"
                        and str(chat.get("id")) == OWNER
                        and message.get("date", 0) >= START_TIME
                    )

                    if not authorized:
                        offset = update["update_id"] + 1
                        continue


                    command = text.strip().lower()

                    if command in ("/connect", "/stop"):

                        action = (
                            "connect"
                            if command == "/connect"
                            else "disconnect"
                        )

                        try:

                            response = await client.post(
                                f"{BASE_URL}/conversation/control",
                                json={"action": action}
                            )

                            response.raise_for_status()

                            result = response.json()

                            if action == "disconnect":
                                clear_polls()
                                clear_messages()

                            if not result.get("changed"):

                                status = (
                                    "Already connected"
                                    if result["chat_active"]
                                    else "Already disconnected"
                                )

                            else:

                                status = (
                                    "Connected"
                                    if result["chat_active"]
                                    else "Disconnected"
                                )

                        except httpx.HTTPStatusError as exc:

                            if exc.response.status_code == 503:
                                status = "WhatsApp customer unavailable."
                            else:
                                status = "Unable to change connection."

                        except httpx.RequestError:

                            status = "Connection service unavailable."

                        await telegram.request(
                            "sendMessage",
                            {
                                "chat_id": OWNER,
                                "text": status
                            }
                        )

                        offset = update["update_id"] + 1
                        continue

                    original = message.get(
                        "reply_to_message", {}
                    )

                    reply_to = whatsapp_message_id(
                        original.get("message_id")
                    )

                    structured = extract_structured(message)

                    if structured:

                        try:

                            response = await client.post(
                                f"{BASE_URL}/send-structured",
                                json={
                                    **structured,
                                    "reply_to": reply_to
                                }
                            )

                            response.raise_for_status()

                            register_message(
                                response.json().get("message_id"),
                                message.get("message_id")
                            )

                            print(
                                "[SUCCESS] Telegram structured -> WhatsApp",
                                flush=True
                            )

                        except Exception:

                            await telegram.request(
                                "sendMessage",
                                {
                                    "chat_id": OWNER,
                                    "text": "Could not send this item."
                                }
                            )

                        offset = update["update_id"] + 1
                        continue

                    media_keys = (
                        "photo", "video", "video_note",
                        "voice", "animation", "sticker",
                        "document"
                    )

                    if any(key in message for key in media_keys):

                        try:

                            health = await client.get(
                                f"{BASE_URL}/health"
                            )

                            health.raise_for_status()

                            status = health.json()

                            if (
                                not status.get("connected")
                                or not status.get("chat_active")
                            ):
                                raise ValueError(
                                    "Conversation disconnected"
                                )

                            media = await download_media(message)

                            if media:

                                media = await asyncio.to_thread(
                                    prepare_media,
                                    media
                                )

                                response = await client.post(
                                    f"{BASE_URL}/send-media",
                                    json={
                                        **media,
                                        "reply_to": reply_to
                                    },
                                    timeout=120
                                )

                                response.raise_for_status()

                                register_message(
                                    response.json().get("message_id"),
                                    message.get("message_id")
                                )

                                print(
                                    "[SUCCESS] Telegram media -> WhatsApp",
                                    flush=True
                                )

                        except Exception as exc:

                            reason = type(exc).__name__

                            if isinstance(exc, (RuntimeError, ValueError)):
                                print(
                                    "[MEDIA FAILURE DETAILS]",
                                    str(exc),
                                    flush=True
                                )

                            if isinstance(exc, httpx.HTTPStatusError):
                                reason += f" HTTP {exc.response.status_code}"

                            print(
                                "[ERROR] Outgoing media:",
                                reason,
                                flush=True
                            )

                            await telegram.request(
                                "sendMessage",
                                {
                                    "chat_id": OWNER,
                                    "text": f"Attachment failed: {reason}"
                                }
                            )

                        offset = update["update_id"] + 1
                        continue

                    if (
                        authorized
                        and text.strip()
                        and not text.startswith("/")
                        and len(text) <= 3000
                    ):

                        response = await client.post(
                            f"{BASE_URL}/send",
                            json={"text": text, "reply_to": reply_to}
                        )

                        if response.status_code == 409:
                            await telegram.request(
                                "sendMessage",
                                {
                                    "chat_id": OWNER,
                                    "text": "Conversation disconnected."
                                }
                            )

                            offset = update["update_id"] + 1
                            continue

                        response.raise_for_status()

                        register_message(
                            response.json().get("message_id"),
                            message.get("message_id")
                        )

                        print(
                            "[SUCCESS] Telegram -> Customer WhatsApp",
                            flush=True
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

    async with httpx.AsyncClient(
        timeout=15,
        headers=HEADERS
    ) as client:

        while True:

            try:

                response = await client.get(
                    f"{BASE_URL}/incoming"
                )

                response.raise_for_status()

                for message in response.json().get(
                    "messages", []
                ):

                    reply_to = telegram_message_id(
                        message.get("reply_to")
                    )

                    if message.get("type") == "reaction":

                        target = telegram_message_id(
                            message["target_id"]
                        )

                        if target:

                            await apply_reaction(
                                OWNER,
                                target,
                                message.get("emoji", "")
                            )

                        else:

                            print(
                                "[REACTION] No mapping for:",
                                message["target_id"],
                                flush=True
                            )

                    elif message.get("type") == "poll_vote":

                        await telegram.request(
                            "sendMessage",
                            {
                                "chat_id": OWNER,
                                "text": format_vote(
                                    message["question"],
                                    message["options"]
                                )
                            }
                        )

                        print(
                            "[SUCCESS] WhatsApp poll response -> Telegram",
                            flush=True
                        )

                    elif message.get("type") == "structured":

                        result = await upload_structured(
                            telegram,
                            OWNER,
                            message["payload"],
                            reply_to=reply_to
                        )

                        register_result(message["id"], result)

                        if message["payload"]["type"] == "poll":
                            remember_poll(result)

                        print(
                            "[SUCCESS] WhatsApp structured -> Telegram",
                            flush=True
                        )

                    elif message.get("type") == "media":

                        try:

                            media = await asyncio.to_thread(
                                prepare_media,
                                message["media"]
                            )

                            result = await upload_media(
                                OWNER,
                                media,
                                reply_to=reply_to
                            )

                            register_result(
                                message["id"],
                                result
                            )

                            print(
                                "[SUCCESS] WhatsApp media -> Telegram",
                                flush=True
                            )

                        except Exception:

                            print(
                                "[ERROR] Media upload failed",
                                flush=True
                            )

                    else:

                        if message.get("type") in (
                            "connected", "disconnected"
                        ):
                            clear_polls()
                            clear_messages()

                        result = await telegram.request(
                            "sendMessage",
                            {
                                "chat_id": OWNER,
                                **(
                                    {
                                        "reply_parameters": {
                                            "message_id": reply_to,
                                            "allow_sending_without_reply": True
                                        }
                                    }
                                    if reply_to else {}
                                ),
                                "text": (
                                    "Connected"
                                    if message.get("type") == "connected"
                                    else "Disconnected"
                                    if message.get("type") == "disconnected"
                                    else message["text"]
                                )
                            }
                        )


                        if message.get("type") == "message":

                            register_result(
                                message["id"],
                                result
                            )

                    ack = await client.post(
                        f"{BASE_URL}/incoming/ack",
                        json={"id": message["id"]}
                    )

                    ack.raise_for_status()

                    print(
                        "[SUCCESS] Customer WhatsApp -> Telegram",
                        flush=True
                    )

            except Exception as exc:

                print(
                    "[ERROR] WhatsApp:",
                    type(exc).__name__,
                    flush=True
                )

            await asyncio.sleep(2)


async def main():

    if not OWNER:
        raise RuntimeError("Telegram owner missing")

    async with httpx.AsyncClient(
        timeout=15,
        headers=HEADERS
    ) as client:

        response = await client.get(
            f"{BASE_URL}/health"
        )

        response.raise_for_status()

        if not response.json().get("connected"):

            raise RuntimeError(
                "Customer WhatsApp is disconnected"
            )

    await telegram.healthcheck()

    print("=" * 50)
    print("OPENCONNECT CUSTOMER SESSION EXPERIMENT")
    print("No intermediate WhatsApp account")
    print("Two participating users")
    print("Private authorized test")
    print("=" * 50)

    await asyncio.gather(
        telegram_loop(),
        whatsapp_loop()
    )


if __name__ == "__main__":

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nExperiment stopped.")
