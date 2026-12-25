import asyncio

from app.session_router import SessionAccessError
from database.message_mappings import MessageRegistry


class MessageDispatcher:

    def __init__(
        self,
        database,
        customer_service,
        consent_checker
    ):

        self.database = database
        self.service = customer_service
        self.consent_checker = consent_checker
        self.locks = {}

    def owner_lock(self, owner):

        owner = str(owner)

        if owner not in self.locks:
            self.locks[owner] = asyncio.Lock()

        return self.locks[owner]

    def registry(self, owner, session_id):

        return MessageRegistry(
            self.database,
            session_id,
            str(owner)
        )

    def check_consent(self, owner, session_id):

        if not self.consent_checker(
            str(owner),
            session_id
        ):
            raise SessionAccessError(
                "Forwarding consent unavailable"
            )

    async def dispatch(
        self,
        owner,
        endpoint,
        payload,
        telegram_message_id=None,
        reply_to=None,
        session_id=None
    ):

        owner = str(owner)

        allowed = {
            "/send",
            "/send-media",
            "/send-structured"
        }

        if endpoint not in allowed:
            raise ValueError(
                "Unsupported dispatch operation"
            )

        async with self.owner_lock(owner):

            selected = self.service.selected_session(owner)

            if session_id and session_id != selected:
                raise SessionAccessError(
                    "Conversation selection changed"
                )

            session_id = selected

            self.check_consent(owner, session_id)

            registry = self.registry(
                owner,
                session_id
            )

            client = await self.service.verified_client(
                owner,
                session_id
            )

            outgoing = dict(payload)

            # Never trust an externally supplied reply ID.
            outgoing.pop("reply_to", None)

            if reply_to:

                original = registry.get_whatsapp_id(
                    reply_to
                )

                if original:
                    outgoing["reply_to"] = original

            if (
                self.service.selected_session(owner)
                != session_id
            ):
                raise SessionAccessError(
                    "Conversation selection changed"
                )

            self.check_consent(owner, session_id)

            self.service.router.get_authorized_session(
                owner,
                session_id
            )

            result = await client.request(
                "POST",
                endpoint,
                outgoing
            )

            if result.get("accepted"):

                registry.register(
                    result.get("message_id"),
                    telegram_message_id
                )

            return result

    async def dispatch_topic(
        self,
        owner,
        endpoint,
        payload,
        telegram_message_id=None,
        reply_to=None,
        session_id=None,
        *, topics, thread_id
    ):

        owner = str(owner)

        allowed = {
            "/send",
            "/send-media",
            "/send-structured"
        }

        if endpoint not in allowed:
            raise ValueError(
                "Unsupported dispatch operation"
            )

        async with self.owner_lock(owner):

            if not session_id or topics.resolve(owner, thread_id) != session_id:
                raise SessionAccessError("Invalid topic route")

            self.check_consent(owner, session_id)

            registry = self.registry(
                owner,
                session_id
            )

            client = await self.service.verified_client(
                owner,
                session_id
            )

            outgoing = dict(payload)

            # Never trust an externally supplied reply ID.
            outgoing.pop("reply_to", None)

            if reply_to:

                original = registry.get_whatsapp_id(
                    reply_to
                )

                if original:
                    outgoing["reply_to"] = original

            if topics.resolve(owner, thread_id) != session_id:
                raise SessionAccessError("Topic route changed")

            self.check_consent(owner, session_id)

            self.service.router.get_authorized_session(
                owner,
                session_id
            )

            result = await client.request(
                "POST",
                endpoint,
                outgoing
            )

            if result.get("accepted"):

                registry.register(
                    result.get("message_id"),
                    telegram_message_id
                )

            return result

    async def select(self, owner, session_id):

        async with self.owner_lock(owner):

            self.check_consent(owner, session_id)

            return await self.service.select(
                owner,
                session_id
            )

    def resolve_incoming_reply(
        self,
        owner,
        session_id,
        whatsapp_message_id
    ):

        self.service.router.get_authorized_session(
            owner,
            session_id
        )

        self.check_consent(owner, session_id)

        return self.registry(
            owner,
            session_id
        ).get_telegram_id(
            whatsapp_message_id
        )
