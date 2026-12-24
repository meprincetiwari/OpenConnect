class ActiveSessionRegistry:

    def __init__(self, database):

        self.database = database

    def initialize(self):

        with self.database.connection() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS active_sessions (
                    telegram_chat_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,

                    FOREIGN KEY (session_id)
                    REFERENCES customer_sessions(session_id)
                );
            """)

    def select(self, telegram_chat_id, session_id):

        owner = str(telegram_chat_id)

        with self.database.connection() as connection:

            connection.execute("BEGIN IMMEDIATE")

            session = connection.execute(
                """
                SELECT session_id
                FROM customer_sessions
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND status = 'authenticated'
                """,
                (session_id, owner)
            ).fetchone()

            if not session:
                return False

            connection.execute(
                """
                INSERT INTO active_sessions (
                    telegram_chat_id,
                    session_id
                )
                VALUES (?, ?)

                ON CONFLICT (telegram_chat_id)
                DO UPDATE SET
                    session_id = excluded.session_id
                """,
                (owner, session_id)
            )

            return True

    def get(self, telegram_chat_id):

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT a.session_id
                FROM active_sessions a

                JOIN customer_sessions s
                ON a.session_id = s.session_id

                WHERE a.telegram_chat_id = ?
                AND s.telegram_chat_id = a.telegram_chat_id
                AND s.status = 'authenticated'
                """,
                (str(telegram_chat_id),)
            ).fetchone()

            return row["session_id"] if row else None

    def clear(self, telegram_chat_id):

        with self.database.connection() as connection:

            connection.execute(
                """
                DELETE FROM active_sessions
                WHERE telegram_chat_id = ?
                """,
                (str(telegram_chat_id),)
            )
