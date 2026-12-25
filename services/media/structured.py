import re


def extract_structured(message):

    if "location" in message:

        location = message["location"]

        return {
            "type": "location",
            "latitude": location["latitude"],
            "longitude": location["longitude"]
        }

    if "venue" in message:

        venue = message["venue"]

        return {
            "type": "location",
            "latitude": venue["location"]["latitude"],
            "longitude": venue["location"]["longitude"],
            "name": venue.get("title", ""),
            "address": venue.get("address", "")
        }

    if "contact" in message:

        contact = message["contact"]

        return {
            "type": "contact",
            "name": (
                contact.get("first_name", "") +
                " " +
                contact.get("last_name", "")
            ).strip(),
            "phone": re.sub(
                r"[\s\-()]",
                "",
                contact["phone_number"]
            )
        }

    if "poll" in message:

        poll = message["poll"]

        return {
            "type": "poll",
            "question": poll["question"],
            "options": [
                option["text"]
                for option in poll["options"]
            ],
            "multiple": poll.get(
                "allows_multiple_answers",
                False
            )
        }

    return None


async def upload_structured(
    telegram, chat_id, payload, reply_to=None, *, thread_id=None
):

    reply_parameters = (
        {
            "reply_parameters": {
                "message_id": int(reply_to),
                "allow_sending_without_reply": True
            }
        }
        if reply_to else {}
    )

    if thread_id is not None:
        reply_parameters["message_thread_id"] = thread_id

    kind = payload["type"]

    if kind == "location":

        return await telegram.request(
            "sendLocation",
            {
                "chat_id": chat_id,
                **reply_parameters,
                "latitude": payload["latitude"],
                "longitude": payload["longitude"]
            }
        )

    if kind == "contacts":

        result = None
        for card in payload["cards"]:

            vcard = card.get("vcard", "")

            match = re.search(
                r"^TEL[^:]*:([^\r\n]+)",
                vcard,
                re.MULTILINE | re.IGNORECASE
            )

            if not match:
                continue

            phone = re.sub(
                r"[\s\-()]",
                "",
                match.group(1)
            )

            if not re.fullmatch(r"\+?[0-9]{7,15}", phone):
                continue

            result = await telegram.request(
                "sendContact",
                {
                    "chat_id": chat_id,
                **reply_parameters,
                    "phone_number": phone,
                    "first_name": card["name"],
                    "vcard": vcard[:2048]
                }
            )

        if result is None:
            raise ValueError("No valid contacts")
        return result

    if kind == "poll":

        return await telegram.request(
            "sendPoll",
            {
                "chat_id": chat_id,
                **reply_parameters,
                "question": payload["question"],
                "options": [
                    {"text": option}
                    for option in payload["options"]
                ],
                "allows_multiple_answers": payload.get(
                    "multiple",
                    False
                ),
                "is_anonymous": False
            }
        )

    raise ValueError("Unsupported structured message")
