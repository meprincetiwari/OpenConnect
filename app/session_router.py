class SessionAccessError(PermissionError):
    pass


class SessionRouter:

    def __init__(self, registry, manager):

        self.registry = registry
        self.manager = manager

    def get_authorized_session(
        self,
        telegram_chat_id,
        session_id
    ):

        session = self.registry.get(
            session_id,
            str(telegram_chat_id)
        )

        if not session:
            raise SessionAccessError(
                "Session unavailable"
            )

        if session["status"] != "authenticated":
            raise SessionAccessError(
                "Session not authenticated"
            )

        return session

    def resolve_worker(
        self,
        telegram_chat_id,
        session_id
    ):

        self.get_authorized_session(
            telegram_chat_id,
            session_id
        )

        worker = self.manager.get(session_id)

        if not worker or not worker.running:
            raise ConnectionError(
                "Customer worker unavailable"
            )

        return worker

    def list_available_sessions(
        self,
        telegram_chat_id
    ):

        sessions = self.registry.list_sessions(
            str(telegram_chat_id)
        )

        return [
            session
            for session in sessions
            if session["status"] == "authenticated"
        ]

    def revoke_session(
        self,
        telegram_chat_id,
        session_id
    ):

        session = self.registry.get(
            session_id,
            str(telegram_chat_id)
        )

        if not session:
            raise SessionAccessError(
                "Session unavailable"
            )

        revoked = self.registry.revoke(
            session_id,
            str(telegram_chat_id)
        )

        self.manager.stop(session_id)

        return revoked
