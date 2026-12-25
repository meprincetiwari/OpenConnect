import asyncio
import time

from adapters.telegram.client import TelegramAdapter

from services.media.reactions import apply_reaction
from services.media.polls import format_vote
from services.media.structured import (
    extract_structured,
    upload_structured
)
from services.media.telegram_media import (
    download_media,
    upload_media
)
from services.media.converter import prepare_media

from app.session_router import SessionAccessError


MEDIA_KEYS = (
    "photo", "video", "video_note",
    "voice", "animation", "sticker",
    "document"
)


class MultiRelay:

    def __init__(self, context, telegram=None):

        self.context = context
        self.telegram = telegram or TelegramAdapter()

        self.routes = {}
        self.polls = {}
        self.last_votes = {}
        self.delivered = set()

        self.start_time = int(time.time())

    def add_route(self, owner, session_id):

        owner = str(owner)

        if owner in self.routes:
            raise ValueError("Owner already has a route")

        if session_id in self.routes.values():
            raise ValueError("Session already assigned")

        self.context.router.get_authorized_session(
            owner, session_id
        )

        self.context.dispatcher.check_consent(
            owner, session_id
        )

        self.routes[owner] = session_id

    def check_route(self, owner, session_id):

        if self.routes.get(owner) != session_id:
            raise SessionAccessError("Invalid route")

        self.context.dispatcher.check_consent(
            owner, session_id
        )

        if self.context.customers.selected_session(
            owner
        ) != session_id:
            raise SessionAccessError("Selection changed")

    def registry(self, owner, session_id):

        return self.context.dispatcher.registry(
            owner, session_id
        )

    async def notify(self, owner, text):

        return await self.telegram.request(
            "sendMessage",
            {"chat_id": owner, "text": text}
        )

    async def verify(self, owner, session_id):

        self.check_route(owner, session_id)

        client = await (
            self.context.customers.verified_client(
                owner, session_id
            )
        )

        self.check_route(owner, session_id)

        return client

    async def send(
        self, owner, session_id,
        endpoint, payload,
        message_id=None, reply_to=None
    ):

        self.check_route(owner, session_id)

        direction = "tg_to_wa"
        deliveries = self.context.deliveries

        if message_id:

            reserved = deliveries.reserve(
                owner, session_id,
                message_id, direction
            )

            if not reserved:

                existing = deliveries.get(
                    owner, session_id,
                    message_id, direction
                )

                if existing["status"] == "delivered":
                    return {
                        "accepted": True,
                        "message_id":
                            existing["destination_id"]
                    }

                raise RuntimeError(
                    "Previous delivery outcome uncertain"
                )

        try:

            result = await self.context.dispatcher.dispatch(
                owner,
                endpoint,
                payload,
                telegram_message_id=message_id,
                reply_to=reply_to,
                session_id=session_id
            )

            if not result.get("accepted"):
                raise RuntimeError("Worker rejected delivery")

            if message_id:

                if not deliveries.finish(
                    owner, session_id,
                    message_id, direction,
                    result.get("message_id")
                ):
                    raise RuntimeError(
                        "Delivery record not finalized"
                    )

            return result

        except BaseException:

            if message_id:

                deliveries.uncertain(
                    owner, session_id,
                    message_id, direction
                )

            raise

    def remember_poll(self, owner, session_id, result):

        poll = result.get("result", {}).get("poll")

        if not poll:
            return

        self.polls[poll["id"]] = {
            "owner": owner,
            "session": session_id,
            "question": poll["question"],
            "options": [
                option["text"]
                for option in poll["options"]
            ]
        }

    def clear_polls(self, owner, session_id):

        for poll_id, poll in list(self.polls.items()):

            if (
                poll["owner"] == owner
                and poll["session"] == session_id
            ):
                self.polls.pop(poll_id, None)
                self.last_votes.pop(poll_id, None)

    async def handle_poll(self, answer):

        owner = str(
            answer.get("user", {}).get("id", "")
        )

        poll_id = answer.get("poll_id")
        poll = self.polls.get(poll_id)

        if not poll or poll["owner"] != owner:
            return

        session_id = poll["session"]

        self.check_route(owner, session_id)

        indices = answer.get("option_ids", [])

        if any(
            not isinstance(index, int)
            or index < 0
            or index >= len(poll["options"])
            for index in indices
        ):
            return

        signature = tuple(sorted(indices))

        if self.last_votes.get(poll_id) == signature:
            return

        options = [
            poll["options"][index]
            for index in indices
        ]

        await self.send(
            owner,
            session_id,
            "/send",
            {
                "text": format_vote(
                    poll["question"], options
                )
            }
        )

        self.last_votes[poll_id] = signature

    async def handle_update(self, update):

        if update.get("poll_answer"):

            await self.handle_poll(
                update["poll_answer"]
            )

            return

        message = update.get("message", {})
        chat = message.get("chat", {})
        owner = str(chat.get("id", ""))

        if (
            chat.get("type") != "private"
            or owner not in self.routes
            or str(
                message.get("from", {}).get("id", "")
            ) != owner
            or message.get("date", 0) < self.start_time
        ):
            return

        session_id = self.routes[owner]

        client = await self.verify(owner, session_id)

        text = message.get("text", "")
        command = text.strip().lower()

        if command == "/connect":

            health = await client.health()

            await self.notify(
                owner,
                "Connected"
                if health.get("chat_active")
                else "Ask the WhatsApp customer to send /connect."
            )

            return

        if command == "/stop":

            await client.request(
                "POST",
                "/conversation/control",
                {"action": "disconnect"}
            )

            self.clear_polls(owner, session_id)

            await self.notify(owner, "Disconnected")

            return

        health = await client.health()

        if not health.get("chat_active"):
            await self.notify(
                owner, "Conversation disconnected."
            )
            return

        message_id = message.get("message_id")

        reply_to = message.get(
            "reply_to_message", {}
        ).get("message_id")

        structured = extract_structured(message)

        if structured:

            await self.send(
                owner, session_id,
                "/send-structured",
                structured,
                message_id, reply_to
            )

        elif any(key in message for key in MEDIA_KEYS):

            media = await download_media(message)

            if not media:
                raise RuntimeError("Unsupported attachment")

            media = await asyncio.to_thread(
                prepare_media, media
            )

            await self.send(
                owner, session_id,
                "/send-media",
                media,
                message_id, reply_to
            )

        elif (
            text.strip()
            and not text.startswith("/")
            and len(text) <= 3000
        ):

            await self.send(
                owner, session_id,
                "/send",
                {"text": text},
                message_id, reply_to
            )

    async def telegram_loop(self):

        offset = 0

        while True:

            try:

                updates = await self.telegram.request(
                    "getUpdates",
                    {
                        "offset": offset,
                        "timeout": 10,
                        "allowed_updates": [
                            "message", "poll_answer"
                        ]
                    }
                )

                for update in updates.get("result", []):

                    try:

                        await self.handle_update(update)

                    except Exception as exc:

                        print(
                            "[TELEGRAM UPDATE ERROR]",
                            type(exc).__name__,
                            flush=True
                        )

                        chat = update.get(
                            "message", {}
                        ).get("chat", {})

                        owner = str(chat.get("id", ""))

                        if (
                            owner in self.routes
                            and chat.get("type") == "private"
                        ):
                            try:
                                await self.notify(
                                    owner,
                                    "Unable to forward this item."
                                )
                            except Exception:
                                pass

                    finally:

                        offset = update["update_id"] + 1

            except Exception as exc:

                print(
                    "[TELEGRAM POLLING ERROR]",
                    type(exc).__name__,
                    flush=True
                )

                await asyncio.sleep(3)

    async def forward_incoming(
        self, owner, session_id, message
    ):

        await self.verify(owner, session_id)

        registry = self.registry(owner, session_id)

        reply_to = registry.get_telegram_id(
            message.get("reply_to")
        )

        kind = message.get("type")

        if kind == "reaction":

            target = registry.get_telegram_id(
                message["target_id"]
            )

            if target:

                await apply_reaction(
                    owner,
                    target,
                    message.get("emoji", "")
                )

            return

        if kind == "media":

            media = await asyncio.to_thread(
                prepare_media,
                message["media"]
            )

            await self.verify(owner, session_id)

            result = await upload_media(
                owner, media,
                reply_to=reply_to
            )

        elif kind == "structured":

            result = await upload_structured(
                self.telegram,
                owner,
                message["payload"],
                reply_to=reply_to
            )

        else:

            if kind == "poll_vote":

                text = format_vote(
                    message["question"],
                    message["options"]
                )

            elif kind in ("connected", "disconnected"):

                self.clear_polls(owner, session_id)

                text = (
                    "Connected"
                    if kind == "connected"
                    else "Disconnected"
                )

            else:

                text = message["text"]

            payload = {
                "chat_id": owner,
                "text": text
            }

            if reply_to:
                payload["reply_parameters"] = {
                    "message_id": reply_to,
                    "allow_sending_without_reply": True
                }

            result = await self.telegram.request(
                "sendMessage", payload
            )

        if (
            not isinstance(result, dict)
            or result.get("ok") is False
        ):
            raise RuntimeError("Telegram delivery failed")

        sent = result.get("result", result)

        if (
            not isinstance(sent, dict)
            or not sent.get("message_id")
        ):
            raise RuntimeError("Delivery not confirmed")

        if kind in ("message", "structured", "media"):

            registry.register(
                message["id"],
                sent["message_id"]
            )

        if (
            kind == "structured"
            and message["payload"]["type"] == "poll"
        ):
            self.remember_poll(
                owner, session_id, result
            )

    async def incoming_loop(self, owner, session_id):

        while True:

            try:

                self.check_route(owner, session_id)

                result = await (
                    self.context.customers.incoming(
                        owner, session_id
                    )
                )

                for message in result.get("messages", []):

                    key = (
                        session_id,
                        message["id"]
                    )

                    registry = self.registry(
                        owner, session_id
                    )

                    already_delivered = (
                        message.get("type") in (
                            "message", "media", "structured"
                        )
                        and registry.get_telegram_id(
                            message["id"]
                        ) is not None
                    )

                    if (
                        key not in self.delivered
                        and not already_delivered
                    ):

                        await self.forward_incoming(
                            owner, session_id, message
                        )

                        self.delivered.add(key)

                    self.check_route(owner, session_id)

                    await (
                        self.context.customers.acknowledge(
                            owner,
                            session_id,
                            message["id"]
                        )
                    )

                    self.delivered.discard(key)

            except Exception as exc:

                print(
                    "[INCOMING ERROR]",
                    session_id[:8],
                    type(exc).__name__,
                    flush=True
                )

            await asyncio.sleep(2)

    async def run(self):

        if not self.routes:
            raise RuntimeError("No customer routes")

        await self.telegram.healthcheck()

        from app.supervisor import WorkerSupervisor

        supervisor = WorkerSupervisor(
            self.context, self
        )

        tasks = [
            self.telegram_loop(),
            supervisor.run()
        ]

        tasks.extend(
            self.incoming_loop(owner, session_id)
            for owner, session_id in self.routes.items()
        )

        print(
            "[READY] Multi-customer relay:",
            len(self.routes),
            "authorized routes",
            flush=True
        )

        await asyncio.gather(*tasks)
