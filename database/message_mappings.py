class MessageRegistry:

    def __init__(
        self,
        database,
        session_id,
        telegram_chat_id
    ):

        if not session_id or not telegram_chat_id:
            raise ValueError("Session and chat IDs required")

        self.database = database
        self.session_id = str(session_id)
        self.telegram_chat_id = str(telegram_chat_id)

    def register(self, whatsapp_id, telegram_id):

        if not whatsapp_id or not telegram_id:
            return

        with self.database.connection() as connection:

            connection.execute(
                """
                INSERT INTO message_mappings (
                    session_id,
                    telegram_chat_id,
                    whatsapp_message_id,
                    telegram_message_id
                )
                VALUES (?, ?, ?, ?)

                ON CONFLICT (
                    session_id,
                    telegram_chat_id,
                    whatsapp_message_id
                )

                DO UPDATE SET
                    telegram_message_id =
                        excluded.telegram_message_id
                """,
                (
                    self.session_id,
                    self.telegram_chat_id,
                    str(whatsapp_id),
                    int(telegram_id)
                )
            )

    def get_telegram_id(self, whatsapp_id):

        if not whatsapp_id:
            return None

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT telegram_message_id
                FROM message_mappings
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND whatsapp_message_id = ?
                """,
                (
                    self.session_id,
                    self.telegram_chat_id,
                    str(whatsapp_id)
                )
            ).fetchone()

        return row["telegram_message_id"] if row else None

    def get_whatsapp_id(self, telegram_id):

        if not telegram_id:
            return None

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT whatsapp_message_id
                FROM message_mappings
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND telegram_message_id = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (
                    self.session_id,
                    self.telegram_chat_id,
                    int(telegram_id)
                )
            ).fetchone()

        return row["whatsapp_message_id"] if row else None

    def clear(self):

        with self.database.connection() as connection:

            connection.execute(
                """
                DELETE FROM message_mappings
                WHERE session_id = ?
                AND telegram_chat_id = ?
                """,
                (
                    self.session_id,
                    self.telegram_chat_id
                )
            )
