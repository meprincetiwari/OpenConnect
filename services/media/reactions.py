import httpx

from services.media.telegram_media import API


EMOJI_ALIASES = {
    "❤": "❤️",
    "♥️": "❤️",
    "👍🏻": "👍",
    "👍🏼": "👍",
    "👍🏽": "👍",
    "👍🏾": "👍",
    "👍🏿": "👍",
    "👎🏻": "👎",
    "👎🏼": "👎",
    "👎🏽": "👎",
    "👎🏾": "👎",
    "👎🏿": "👎"
}


async def apply_reaction(chat_id, message_id, emoji):

    emoji = EMOJI_ALIASES.get(emoji, emoji)

    payload = {
        "chat_id": chat_id,
        "message_id": int(message_id),
        "reaction": (
            [{"type": "emoji", "emoji": emoji}]
            if emoji else []
        ),
        "is_big": False
    }

    try:

        async with httpx.AsyncClient(timeout=20) as client:

            response = await client.post(
                f"{API}/setMessageReaction",
                json=payload
            )

            result = response.json()

    except (httpx.RequestError, ValueError) as exc:

        print(
            "[REACTION API]",
            type(exc).__name__,
            flush=True
        )

        return False

    if not result.get("ok"):

        print(
            "[REACTION API]",
            result.get("error_code"),
            result.get("description"),
            "Emoji:", repr(emoji),
            "Message ID:", message_id,
            flush=True
        )

        return False

    print(
        "[SUCCESS] Native Telegram reaction applied",
        flush=True
    )

    return True
