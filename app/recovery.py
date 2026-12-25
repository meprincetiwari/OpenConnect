class SessionRecovery:

    def __init__(self, context):
        self.context = context

    def resolve(self, owner):

        sessions = self.context.sessions.list_sessions(
            str(owner)
        )

        authenticated = [
            session for session in sessions
            if session["status"] == "authenticated"
        ]

        if len(authenticated) > 1:
            raise RuntimeError(
                "Multiple authenticated sessions found"
            )

        if authenticated:
            return authenticated[0]["session_id"], True

        session_id = self.context.sessions.create(
            str(owner)
        )

        return session_id, False

    def bind_identity(
        self, owner, session_id, identity, restored
    ):

        if not identity:
            raise PermissionError(
                "Missing WhatsApp identity"
            )

        if restored:

            session = self.context.router.get_authorized_session(
                owner, session_id
            )

            if session["whatsapp_identity"] != identity:
                raise PermissionError(
                    "Restored WhatsApp identity mismatch"
                )

            return True

        return self.context.sessions.authenticate(
            session_id, owner, identity
        )

    def suspend(self, owner, session_id):

        self.context.consent.revoke(
            owner, session_id
        )

        self.context.manager.stop(session_id)
