import asyncio

from adapters.telegram.client import TelegramAdapter


async def main():

    adapter = TelegramAdapter()

    result = await adapter.request(
        "getUpdates",
        {
            "timeout": 10,
            "allowed_updates": ["message"]
        }
    )

    updates = result.get("result", [])

    if not updates:
        print("No messages found. Send a message to your bot.")
        return

    for update in updates:

        message = update.get("message", {})
        chat = message.get("chat", {})

        if chat.get("type") != "private":
            continue

        print("-" * 40)
        print("CHAT ID:", chat.get("id"))
        print("USERNAME:", chat.get("username"))
        print("MESSAGE:", message.get("text"))
        print("-" * 40)


if __name__ == "__main__":
    asyncio.run(main())
