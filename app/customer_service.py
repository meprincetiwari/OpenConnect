from app.session_router import SessionAccessError
from app.worker_client import (
    WorkerClient,
    WorkerIdentityError
)


class CustomerService:

    def __init__(
        self,
        sessions,
        active_sessions,
        manager,
        router,
        client_factory=WorkerClient
    ):

        self.sessions = sessions
        self.active_sessions = active_sessions
        self.manager = manager
        self.router = router
        self.client_factory = client_factory

    def selected_session(self, owner):

        session_id = self.active_sessions.get(
            str(owner)
        )

        if not session_id:
            raise SessionAccessError(
                "No authorized conversation selected"
            )

        return session_id

    async def verified_client(
        self,
        owner,
        session_id
    ):

        session = self.router.get_authorized_session(
            owner,
            session_id
        )

        worker = self.router.resolve_worker(
            owner,
            session_id
        )

        client = self.client_factory(worker)

        health = await client.ready()

        if health.get("forwarding_approved") is not True:
            raise SessionAccessError(
                "Customer forwarding approval unavailable"
            )

        expected = session["whatsapp_identity"]
        actual = health.get("whatsapp_identity")

        if not expected or actual != expected:

            raise WorkerIdentityError(
                "Authenticated WhatsApp identity mismatch"
            )

        # Recheck authorization after the network request.
        self.router.get_authorized_session(
            owner,
            session_id
        )

        return client

    async def select(self, owner, session_id):

        await self.verified_client(
            owner,
            session_id
        )

        if not self.active_sessions.select(
            owner,
            session_id
        ):

            raise SessionAccessError(
                "Conversation selection denied"
            )

        return True

    async def send(
        self,
        owner,
        endpoint,
        payload
    ):

        allowed = {
            "/send",
            "/send-media",
            "/send-structured"
        }

        if endpoint not in allowed:
            raise ValueError(
                "Unsupported message operation"
            )

        session_id = self.selected_session(owner)

        client = await self.verified_client(
            owner,
            session_id
        )

        return await client.request(
            "POST",
            endpoint,
            payload
        )

    async def control(self, owner, action):

        if action not in ("connect", "disconnect"):
            raise ValueError("Invalid action")

        session_id = self.selected_session(owner)

        client = await self.verified_client(
            owner,
            session_id
        )

        return await client.request(
            "POST",
            "/conversation/control",
            {"action": action}
        )

    async def incoming(self, owner, session_id):

        client = await self.verified_client(
            owner,
            session_id
        )

        result = await client.request(
            "GET",
            "/incoming"
        )

        self.router.get_authorized_session(
            owner,
            session_id
        )

        return result

    async def acknowledge(
        self,
        owner,
        session_id,
        message_id
    ):

        client = await self.verified_client(
            owner,
            session_id
        )

        return await client.request(
            "POST",
            "/incoming/ack",
            {"id": message_id}
        )
