import asyncio
import time
import secrets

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


class TopicRelay:

    def __init__(self, context, owners, telegram=None):
        self.context = context
        self.telegram = telegram or TelegramAdapter()
        self.owners = set(map(str, owners))
        self.pending_media = {}
        self.direct_media = {}
        self.routes = {}  # (owner, thread_id) -> session_id
        self.polls = {}
        self.last_votes = {}
        self.delivered = set()
        self.start_time = int(time.time())
        self.incoming_tasks = {}
        self.onboard = None
        self.manage = None
        self.onboarding_task = None

    def add_route(self, owner, session_id):
        owner = str(owner)
        thread = self.context.topics.thread(owner, session_id)
        if owner not in self.owners or thread is None:
            raise SessionAccessError("No authorized topic")
        self.context.router.get_authorized_session(owner, session_id)
        self.context.dispatcher.check_consent(owner, session_id)
        if (owner, thread) in self.routes or session_id in self.routes.values():
            raise ValueError("Duplicate route")
        self.direct_media.pop(owner, None)
        self.routes[owner, thread] = session_id
        self.incoming_tasks[session_id] = asyncio.create_task(self.incoming_loop(owner, session_id))

    async def remove_route(self, owner, session_id):
        self.direct_media.pop(str(owner), None)
        for key, value in list(self.routes.items()):
            if key[0] == owner and value == session_id:
                self.routes.pop(key)
        self.clear_polls(owner, session_id)
        task = self.incoming_tasks.pop(session_id, None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def route_pairs(self):
        return [(owner, session) for (owner, thread), session in self.routes.items()]

    def check_route(self, owner, session_id):
        thread = self.context.topics.thread(owner, session_id)
        if thread is None or self.routes.get((owner, thread)) != session_id:
            raise SessionAccessError("Invalid topic route")
        self.context.dispatcher.check_consent(owner, session_id)
        return thread

    def registry(self, owner, session_id):

        return self.context.dispatcher.registry(
            owner, session_id
        )

    async def notify(self, owner, text, thread_id=None):
        payload = {"chat_id": owner, "text": text}
        if thread_id not in (None, 1):
            payload["message_thread_id"] = thread_id
        return await self.telegram.request("sendMessage", payload)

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

            result = await self.context.dispatcher.dispatch_topic(
                owner,
                endpoint,
                payload,
                telegram_message_id=message_id,
                reply_to=reply_to,
                session_id=session_id,
                topics=self.context.topics,
                thread_id=self.check_route(owner, session_id)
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

    def expire_unrouted_media(self):
        now = time.monotonic()
        for token, batch in list(self.pending_media.items()):
            if batch["expires"] <= now:
                self.pending_media.pop(token, None)

    async def queue_unrouted_media(self, owner, message):
        # No inferred/last-used destination. Only the owner can explicitly
        # select a destination from the active, authorized topic list.
        self.expire_unrouted_media()
        if not any(o == owner for o, _ in self.routes):
            await self.notify(owner, "No active customer. Use /contacts and /resume.")
            return
        album = message.get("media_group_id")
        if album:
            for batch in self.pending_media.values():
                if (batch["owner"] == owner and batch["album"] == album
                        and batch["prompt"] is None and len(batch["items"]) < 10):
                    if all(m["message_id"] != message["message_id"] for m in batch["items"]):
                        batch["items"].append(dict(message))
                    return
        if len(self.pending_media) >= 100 or sum(b["owner"] == owner for b in self.pending_media.values()) >= 10:
            await self.notify(owner, "Attachment queue full. Confirm or cancel the earlier attachments first.")
            return
        token = secrets.token_hex(12)
        self.pending_media[token] = {
            "owner": owner, "album": album, "items": [dict(message)],
            "expires": time.monotonic() + 300, "prompt": None, "routes": {},
        }

    async def prompt_unrouted_media(self):
        self.expire_unrouted_media()
        for token, batch in list(self.pending_media.items()):
            if batch["prompt"] is not None:
                continue
            owner = batch["owner"]
            buttons = []
            with self.context.database.connection() as db:
                for (route_owner, thread), sid in self.routes.items():
                    if route_owner != owner:
                        continue
                    try:
                        self.check_route(owner, sid)
                    except SessionAccessError:
                        continue
                    row = db.execute(
                        "SELECT title FROM conversation_topics WHERE telegram_chat_id=? AND thread_id=? AND session_id=?",
                        (owner, thread, sid)
                    ).fetchone()
                    if not row:
                        continue
                    batch["routes"][thread] = sid
                    buttons.append([{"text": f"{row[0][:45]} (#{thread})", "callback_data": f"ocm:{token}:{thread}"}])
            if not buttons:
                self.pending_media.pop(token, None)
                await self.notify(owner, "Attachment not sent: no authorized active customer.")
                continue
            buttons.append([{"text": "Cancel", "callback_data": f"ocm:{token}:cancel"}])
            try:
                result = await self.telegram.request("sendMessage", {
                    "chat_id": owner,
                    "text": f"Select the recipient of {len(batch['items'])} attachment(s), received without a topic. Nothing has been sent. Expires in 5 minutes.",
                    "reply_markup": {"inline_keyboard": buttons},
                })
                batch["prompt"] = result["result"]["message_id"]
            except Exception as exc:
                # Do not repeatedly create prompts on ambiguous network failures.
                self.pending_media.pop(token, None)
                print("[MEDIA PROMPT ERROR]", type(exc).__name__, flush=True)

    async def handle_media_choice(self, query):
        data = query.get("data", "")
        if not isinstance(data, str) or not data.startswith("ocm:"):
            return
        self.expire_unrouted_media()
        parts = data.split(":")
        owner = str(query.get("from", {}).get("id", ""))
        prompt = query.get("message") or {}
        chat = prompt.get("chat") or {}
        batch = self.pending_media.get(parts[1]) if len(parts) == 3 else None
        async def answer(text):
            try:
                await self.telegram.request("answerCallbackQuery", {"callback_query_id": query["id"], "text": text})
            except Exception:
                pass
        if (not batch or owner not in self.owners or batch["owner"] != owner
                or chat.get("type") != "private" or str(chat.get("id")) != owner
                or batch["prompt"] is None or prompt.get("message_id") != batch["prompt"]):
            await answer("Expired or unauthorized selection.")
            return
        token, choice = parts[1:]
        if choice == "cancel":
            self.pending_media.pop(token, None)
            await answer("Cancelled. Nothing sent.")
            return
        if not choice.isdecimal():
            await answer("Invalid recipient.")
            return
        thread = int(choice)
        sid = batch["routes"].get(thread)
        if not sid or self.routes.get((owner, thread)) != sid:
            await answer("Contact is no longer active.")
            return
        try:
            self.check_route(owner, sid)
        except SessionAccessError:
            await answer("Contact is no longer authorized.")
            return
        # Consume before sending: a double tap cannot send a second time.
        self.pending_media.pop(token, None)
        await answer("Recipient selected.")
        # Reuse the original message handling path, including live consent,
        # media converters, reply checks, and delivery reservation.
        failures = 0
        for original in batch["items"]:
            try:
                await self.verify(owner, sid)
                message = dict(original, message_thread_id=thread)
                await self.handle_update({"message": message})
            except Exception as exc:
                failures += 1
                print("[CONFIRMED MEDIA ERROR]", type(exc).__name__, flush=True)
        # Do not claim successful delivery merely because a handler returned.
        await self.notify(owner, f"Processed {len(batch['items'])} confirmed attachment(s); {failures} processing error(s). Check the customer topic for delivery errors.", thread)

    async def handle_update(self, update):
        if update.get("callback_query"):
            await self.handle_media_choice(update["callback_query"])
            return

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
            or owner not in self.owners
            or str(
                message.get("from", {}).get("id", "")
            ) != owner
            or message.get("date", 0) < self.start_time
        ):
            return

        thread_id = message.get("message_thread_id")

        if thread_id is None:

            original = message.get("reply_to_message") or {}
            original_id = original.get("message_id")
            original_thread = original.get("message_thread_id")

            candidates = []

            if type(original_id) is int:

                for (route_owner, route_thread), sid in self.routes.items():

                    if route_owner != owner:
                        continue

                    if (
                        original_thread is not None
                        and original_thread != route_thread
                    ):
                        continue

                    if self.registry(
                        owner, sid
                    ).get_whatsapp_id(original_id):

                        candidates.append(route_thread)

            if len(candidates) == 1:
                thread_id = candidates[0]
        text = message.get("text", "")
        command = text.strip().lower()
        session_id = self.routes.get((owner, thread_id))




        parts = text.strip().split(maxsplit=1)
        verb = parts[0].lower().split("@")[0] if parts else ""
        argument = parts[1].strip() if len(parts) > 1 else ""
        if verb == "/cancelonboarding":
            # The active request belongs to the same authenticated owner.
            if getattr(self, "onboarding_owner", None) == owner and self.onboarding_task and not self.onboarding_task.done():
                self.onboarding_task.cancel()
                await asyncio.gather(self.onboarding_task, return_exceptions=True)
                await self.notify(owner, "Onboarding cancelled.", thread_id)
            return
        if verb in ("/contacts", "/resume", "/relink", "/newcontact") and self.manage:
            if verb == "/newcontact" and session_id is not None:
                await self.notify(owner, "Use /newcontact from General.", thread_id)
                return
            before = self.onboarding_task
            await self.manage(owner, thread_id, verb, argument)
            if self.onboarding_task is not before:
                self.onboarding_owner = owner
            return
        active_routes = [
            (tid, sid)
            for (oid, tid), sid in self.routes.items()
            if oid == owner
        ]

        if verb == "/directmedia":

            if len(active_routes) != 1:
                await self.notify(
                    owner,
                    "Direct media requires exactly one active contact."
                )
                return

            target_thread, target_session = active_routes[0]

            if session_id != target_session:
                await self.notify(
                    owner,
                    "Enable /directmedia inside the customer topic."
                )
                return

            await self.verify(owner, target_session)

            self.direct_media[owner] = (
                target_thread, target_session
            )

            await self.notify(
                owner,
                "Direct media enabled. All attachments without "
                "a topic will be sent to THIS contact, including "
                "attachments sent from All Messages. "
                "Use /directmediaoff to disable.",
                target_thread
            )

            return

        if verb == "/directmediaoff":
            self.direct_media.pop(owner, None)
            await self.notify(owner, "Direct media disabled.")
            return

        if session_id is None:

            has_attachment = (
                any(key in message for key in MEDIA_KEYS)
                or extract_structured(message)
            )

            if thread_id is None and has_attachment:

                target = self.direct_media.get(owner)

                if (
                    target is not None
                    and active_routes == [target]
                ):
                    thread_id, session_id = target
                    self.check_route(owner, session_id)
                else:
                    await self.queue_unrouted_media(
                        owner, message
                    )
                    return
            else:
                return

        client = await self.verify(owner, session_id)

        if command == "/connect":

            health = await client.health()

            await self.notify(
                owner,
                "Connected"
                if health.get("chat_active")
                else "Ask the WhatsApp customer to send /connect.",
                thread_id
            )

            return

        if command == "/stop":

            await client.request(
                "POST",
                "/conversation/control",
                {"action": "disconnect"}
            )

            self.clear_polls(owner, session_id)

            await self.notify(owner, "Disconnected", thread_id)

            return

        health = await client.health()

        if not health.get("chat_active"):
            await self.notify(
                owner, "Conversation disconnected.", thread_id
            )
            return

        message_id = message.get("message_id")

        original = message.get("reply_to_message", {})
        if original and original.get("message_thread_id", thread_id) != thread_id:
            raise SessionAccessError("Cross-topic reply rejected")
        reply_to = original.get("message_id")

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
            media = await asyncio.to_thread(prepare_media, media)
            await self.send(owner, session_id, "/send-media", media, message_id, reply_to)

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
                            "message", "poll_answer", "callback_query"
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
                            owner in self.owners
                            and chat.get("type") == "private"
                            and str(update.get("message", {}).get("from", {}).get("id", "")) == owner
                        ):
                            try:
                                await self.notify(
                                    owner,
                                    "Unable to forward this item.",
                                    update.get("message", {}).get("message_thread_id")
                                )
                            except Exception:
                                pass

                    finally:

                        offset = update["update_id"] + 1

                await self.prompt_unrouted_media()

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

        thread_id = self.check_route(owner, session_id)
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

                applied = await apply_reaction(
                    owner,
                    target,
                    message.get("emoji", "")
                )
                if not applied:
                    print("[REACTION] Unsupported or rejected; skipping without blocking incoming messages", flush=True)

            return

        if kind == "media":

            media = await asyncio.to_thread(
                prepare_media,
                message["media"]
            )

            await self.verify(owner, session_id)

            result = await upload_media(
                owner, media,
                reply_to=reply_to, thread_id=thread_id
            )

        elif kind == "structured":

            result = await upload_structured(
                self.telegram,
                owner,
                message["payload"],
                reply_to=reply_to, thread_id=thread_id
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
                "message_thread_id": thread_id,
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
        if not isinstance(sent, dict) or sent.get("message_thread_id") != thread_id:
            raise RuntimeError("Telegram returned unexpected topic")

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
        await self.telegram.healthcheck()
        tasks = [asyncio.create_task(self.telegram_loop())]
        try:
            await asyncio.gather(*tasks)
        finally:
            tasks += list(self.incoming_tasks.values())
            if self.onboarding_task:
                tasks.append(self.onboarding_task)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
