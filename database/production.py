import sqlite3

from contextlib import contextmanager
from pathlib import Path

from config.runtime import runtime


class ProductionDatabase:

    def __init__(self, path=None):

        self.path = Path(
            path or runtime.database_path
        )

    @contextmanager
    def connection(self):

        connection = sqlite3.connect(
            self.path,
            timeout=10
        )

        connection.row_factory = sqlite3.Row

        try:

            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 5000")

            yield connection

            connection.commit()

        except Exception:

            connection.rollback()
            raise

        finally:

            connection.close()

    def initialize(self):

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
            mode=0o700
        )

        self.path.touch(mode=0o600, exist_ok=True)
        self.path.chmod(0o600)

        with self.connection() as connection:

            connection.execute("PRAGMA journal_mode = WAL")

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS message_mappings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    telegram_chat_id TEXT NOT NULL,
                    whatsapp_message_id TEXT NOT NULL,
                    telegram_message_id INTEGER NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

                    UNIQUE (
                        session_id,
                        telegram_chat_id,
                        whatsapp_message_id
                    )
                );

                CREATE INDEX IF NOT EXISTS idx_mapping_telegram
                ON message_mappings (
                    session_id,
                    telegram_chat_id,
                    telegram_message_id
                );

                CREATE INDEX IF NOT EXISTS idx_mapping_created
                ON message_mappings (created_at);
            """)


database = ProductionDatabase()
