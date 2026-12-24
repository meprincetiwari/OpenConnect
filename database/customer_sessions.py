import uuid
import time


class SessionRegistry:

    def __init__(self, database):
        self.database = database

    def initialize(self):

        with self.database.connection() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS customer_sessions (
                    session_id TEXT PRIMARY KEY,
                    telegram_chat_id TEXT NOT NULL,
                    whatsapp_identity TEXT,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK (
                            status IN (
                                'pending',
                                'authenticated',
                                'revoked'
                            )
                        ),
                    created_at INTEGER NOT NULL,
                    authenticated_at INTEGER,
                    revoked_at INTEGER
                );

                CREATE INDEX IF NOT EXISTS idx_customer_owner
                ON customer_sessions (
                    telegram_chat_id,
                    status
                );

                CREATE UNIQUE INDEX IF NOT EXISTS
                    idx_active_whatsapp_identity
                ON customer_sessions (whatsapp_identity)
                WHERE status = 'authenticated';
            """)

    def create(self, telegram_chat_id):

        owner = str(telegram_chat_id).strip()

        if not owner:
            raise ValueError("Telegram owner required")

        session_id = uuid.uuid4().hex

        with self.database.connection() as connection:

            connection.execute(
                """
                INSERT INTO customer_sessions (
                    session_id,
                    telegram_chat_id,
                    created_at
                )
                VALUES (?, ?, ?)
                """,
                (session_id, owner, int(time.time()))
            )

        return session_id

    def get(self, session_id, telegram_chat_id):

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT *
                FROM customer_sessions
                WHERE session_id = ?
                AND telegram_chat_id = ?
                """,
                (session_id, str(telegram_chat_id))
            ).fetchone()

        return dict(row) if row else None

    def list_sessions(self, telegram_chat_id):

        with self.database.connection() as connection:

            rows = connection.execute(
                """
                SELECT *
                FROM customer_sessions
                WHERE telegram_chat_id = ?
                AND status != 'revoked'
                ORDER BY created_at
                """,
                (str(telegram_chat_id),)
            ).fetchall()

        return [dict(row) for row in rows]

    def authenticate(
        self,
        session_id,
        telegram_chat_id,
        whatsapp_identity
    ):

        identity = str(whatsapp_identity).strip()

        if not identity:
            raise ValueError("WhatsApp identity required")

        with self.database.connection() as connection:

            result = connection.execute(
                """
                UPDATE customer_sessions
                SET whatsapp_identity = ?,
                    status = 'authenticated',
                    authenticated_at = ?
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND status = 'pending'
                """,
                (
                    identity,
                    int(time.time()),
                    session_id,
                    str(telegram_chat_id)
                )
            )

            return result.rowcount == 1

    def revoke(self, session_id, telegram_chat_id):

        with self.database.connection() as connection:

            result = connection.execute(
                """
                UPDATE customer_sessions
                SET status = 'revoked',
                    revoked_at = ?
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND status != 'revoked'
                """,
                (
                    int(time.time()),
                    session_id,
                    str(telegram_chat_id)
                )
            )

            if result.rowcount != 1:
                return False

            connection.execute(
                """
                DELETE FROM message_mappings
                WHERE session_id = ?
                AND telegram_chat_id = ?
                """,
                (session_id, str(telegram_chat_id))
            )

            return True
