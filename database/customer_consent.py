import time


CONSENT_VERSION = "1.0"


class ConsentRegistry:

    def __init__(self, database):
        self.database = database

    def initialize(self):

        with self.database.connection() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS customer_consent (
                    session_id TEXT PRIMARY KEY,
                    telegram_chat_id TEXT NOT NULL,
                    whatsapp_identity TEXT NOT NULL,
                    consent_version TEXT NOT NULL,
                    granted_at INTEGER NOT NULL,
                    revoked_at INTEGER,

                    FOREIGN KEY (session_id)
                    REFERENCES customer_sessions(session_id)
                );
            """)

    def grant(self, owner, session_id, verified_identity):

        owner = str(owner)

        with self.database.connection() as connection:

            connection.execute("BEGIN IMMEDIATE")

            session = connection.execute(
                """
                SELECT whatsapp_identity
                FROM customer_sessions
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND status = 'authenticated'
                """,
                (session_id, owner)
            ).fetchone()

            if (
                not session
                or not verified_identity
                or session["whatsapp_identity"] != verified_identity
            ):
                return False

            connection.execute(
                """
                INSERT INTO customer_consent (
                    session_id,
                    telegram_chat_id,
                    whatsapp_identity,
                    consent_version,
                    granted_at,
                    revoked_at
                )
                VALUES (?, ?, ?, ?, ?, NULL)

                ON CONFLICT (session_id)
                DO UPDATE SET
                    telegram_chat_id = excluded.telegram_chat_id,
                    whatsapp_identity = excluded.whatsapp_identity,
                    consent_version = excluded.consent_version,
                    granted_at = excluded.granted_at,
                    revoked_at = NULL
                """,
                (
                    session_id,
                    owner,
                    verified_identity,
                    CONSENT_VERSION,
                    int(time.time())
                )
            )

            return True

    def has_consent(self, owner, session_id):

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT 1
                FROM customer_consent c
                JOIN customer_sessions s
                    ON c.session_id = s.session_id

                WHERE c.session_id = ?
                AND c.telegram_chat_id = ?
                AND s.telegram_chat_id = c.telegram_chat_id
                AND s.whatsapp_identity = c.whatsapp_identity
                AND s.status = 'authenticated'
                AND c.revoked_at IS NULL
                AND c.consent_version = ?
                """,
                (
                    session_id,
                    str(owner),
                    CONSENT_VERSION
                )
            ).fetchone()

            return row is not None

    def revoke(self, owner, session_id):

        with self.database.connection() as connection:

            result = connection.execute(
                """
                UPDATE customer_consent
                SET revoked_at = ?
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND revoked_at IS NULL
                """,
                (
                    int(time.time()),
                    session_id,
                    str(owner)
                )
            )

            return result.rowcount == 1
