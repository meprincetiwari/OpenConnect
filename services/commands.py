from database import contacts


HELP = """
OpenConnect

/connect NUMBER - Connect with a WhatsApp contact
/contacts - List connections
/chat ID - Select a conversation
/disconnect ID - Remove a connection
/status - Current conversation
/help - Show available commands

All connections require recipient consent.
"""


async def handle_command(
    telegram_id,
    text,
    reply,
    allowed_jids
):

    parts = text.strip().split()
    command = parts[0].lower()

    if command in ("/start", "/help"):
        await reply(HELP)
        return True

    if command == "/connect":

        if len(parts) != 2:
            await reply("Usage: /connect COUNTRY_CODE_NUMBER")
            return True

        try:
            jid = contacts.normalize_number(parts[1])

            if jid not in allowed_jids:
                await reply(
                    "This number is not approved for private testing."
                )
                return True

            code = contacts.create_request(
                telegram_id,
                jid
            )

            await reply(
                "Connection request created.\n\n"
                "Share this instruction privately with your contact.\n"
                "Ask them to send the following message to the "
                "OpenConnect WhatsApp gateway:\n\n"
                f"/accept {code}\n\n"
                "This code expires in 10 minutes."
            )

        except ValueError as exc:
            await reply(str(exc))

        return True

    if command == "/contacts":

        rows = contacts.list_contacts(telegram_id)

        if not rows:
            await reply("No contacts. Use /connect first.")
            return True

        result = ["Your connections:\n"]

        for row in rows:
            number = row["whatsapp_jid"].split("@")[0]
            result.append(
                f'{row["id"]}. +{number} — {row["status"]}'
            )

        await reply("\n".join(result))
        return True

    if command == "/chat":

        if len(parts) != 2 or not parts[1].isdigit():
            await reply("Usage: /chat CONTACT_ID")
            return True

        if contacts.select_contact(
            telegram_id, int(parts[1])
        ):
            await reply("Conversation selected.")
        else:
            await reply("Contact unavailable or not approved.")

        return True

    if command == "/disconnect":

        if len(parts) != 2 or not parts[1].isdigit():
            await reply("Usage: /disconnect CONTACT_ID")
            return True

        if contacts.revoke(telegram_id, int(parts[1])):
            await reply("Connection revoked.")
        else:
            await reply("Contact not found.")

        return True

    if command == "/status":

        row = contacts.active_contact(telegram_id)

        if not row:
            await reply("No active conversation.")
        else:
            number = row["whatsapp_jid"].split("@")[0]
            await reply(f"Active conversation: +{number}")

        return True

    if command.startswith("/"):
        await reply("Unknown command. Use /help.")
        return True

    return False
