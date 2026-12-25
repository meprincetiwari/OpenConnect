import time


class DeliveryRegistry:

    def __init__(self, database):
        self.database = database

    def initialize(self):

        with self.database.connection() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS deliveries (
                    session_id TEXT NOT NULL,
                    telegram_chat_id TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    direction TEXT NOT NULL
                        CHECK (
                            direction IN ('tg_to_wa', 'wa_to_tg')
                        ),
                    status TEXT NOT NULL
                        CHECK (
                            status IN (
                                'processing',
                                'delivered',
                                'uncertain'
                            )
                        ),
                    destination_id TEXT,
                    updated_at INTEGER NOT NULL,

                    PRIMARY KEY (
                        session_id,
                        telegram_chat_id,
                        source_id,
                        direction
                    )
                );
            """)

    def reserve(
        self, owner, session_id, source_id, direction
    ):

        if not source_id:
            raise ValueError("Source ID required")

        with self.database.connection() as connection:

            result = connection.execute(
                """
                INSERT INTO deliveries (
                    session_id,
                    telegram_chat_id,
                    source_id,
                    direction,
                    status,
                    updated_at
                )
                VALUES (?, ?, ?, ?, 'processing', ?)

                ON CONFLICT DO NOTHING
                """,
                (
                    session_id,
                    str(owner),
                    str(source_id),
                    direction,
                    int(time.time())
                )
            )

            return result.rowcount == 1

    def get(
        self, owner, session_id, source_id, direction
    ):

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT *
                FROM deliveries
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND source_id = ?
                AND direction = ?
                """,
                (
                    session_id,
                    str(owner),
                    str(source_id),
                    direction
                )
            ).fetchone()

            return dict(row) if row else None

    def finish(
        self, owner, session_id, source_id,
        direction, destination_id
    ):

        if not destination_id:
            raise ValueError("Destination ID required")

        with self.database.connection() as connection:

            result = connection.execute(
                """
                UPDATE deliveries
                SET status = 'delivered',
                    destination_id = ?,
                    updated_at = ?
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND source_id = ?
                AND direction = ?
                AND status = 'processing'
                """,
                (
                    str(destination_id),
                    int(time.time()),
                    session_id,
                    str(owner),
                    str(source_id),
                    direction
                )
            )

            return result.rowcount == 1

    def uncertain(
        self, owner, session_id, source_id, direction
    ):

        with self.database.connection() as connection:

            connection.execute(
                """
                UPDATE deliveries
                SET status = 'uncertain',
                    updated_at = ?
                WHERE session_id = ?
                AND telegram_chat_id = ?
                AND source_id = ?
                AND direction = ?
                AND status = 'processing'
                """,
                (
                    int(time.time()),
                    session_id,
                    str(owner),
                    str(source_id),
                    direction
                )
            )
