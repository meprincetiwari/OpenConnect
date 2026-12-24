import hashlib
import re
import secrets
import sqlite3
import time

from contextlib import contextmanager
from pathlib import Path


DB_PATH = Path(__file__).parent / "conversations.db"


@contextmanager
def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")

    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                telegram_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id TEXT NOT NULL,
                whatsapp_jid TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                consent_hash TEXT,
                expires_at INTEGER,
                created_at INTEGER NOT NULL,
                FOREIGN KEY (telegram_id)
                    REFERENCES users(telegram_id),
                UNIQUE (telegram_id, whatsapp_jid)
            );

            CREATE UNIQUE INDEX IF NOT EXISTS
                unique_approved_whatsapp
            ON conversations(whatsapp_jid)
            WHERE status = 'approved';

            CREATE TABLE IF NOT EXISTS active_conversations (
                telegram_id TEXT PRIMARY KEY,
                conversation_id INTEGER NOT NULL,
                FOREIGN KEY (telegram_id)
                    REFERENCES users(telegram_id),
                FOREIGN KEY (conversation_id)
                    REFERENCES conversations(id)
            );
        """)

    DB_PATH.chmod(0o600)


def register_user(telegram_id, display_name="User"):
    telegram_id = str(telegram_id)

    with connect() as db:
        db.execute("""
            INSERT INTO users
            VALUES (?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                display_name = excluded.display_name
        """, (
            telegram_id,
            display_name,
            int(time.time())
        ))

    return telegram_id


def normalize_number(number):
    number = re.sub(r"[\s+\-]", "", number)

    if not re.fullmatch(r"[1-9][0-9]{7,14}", number):
        raise ValueError("Invalid international phone number")

    return f"{number}@s.whatsapp.net"


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def request_connection(telegram_id, number):
    telegram_id = str(telegram_id)
    jid = normalize_number(number)
    code = secrets.token_urlsafe(16)
    now = int(time.time())

    with connect() as db:

        existing = db.execute("""
            SELECT * FROM conversations
            WHERE whatsapp_jid = ?
              AND status = 'approved'
        """, (jid,)).fetchone()

        if existing:
            raise ValueError(
                "WhatsApp contact already has an approved connection"
            )

        db.execute("""
            INSERT INTO conversations (
                telegram_id,
                whatsapp_jid,
                status,
                consent_hash,
                expires_at,
                created_at
            )
            VALUES (?, ?, 'pending', ?, ?, ?)
            ON CONFLICT(telegram_id, whatsapp_jid)
            DO UPDATE SET
                status = 'pending',
                consent_hash = excluded.consent_hash,
                expires_at = excluded.expires_at
            WHERE conversations.status != 'approved'
        """, (
            telegram_id,
            jid,
            digest(code),
            now + 600,
            now
        ))

        row = db.execute("""
            SELECT id FROM conversations
            WHERE telegram_id = ?
              AND whatsapp_jid = ?
              AND consent_hash = ?
        """, (
            telegram_id,
            jid,
            digest(code)
        )).fetchone()

        if not row:
            raise ValueError("Connection already approved")

    return {
        "conversation_id": row["id"],
        "whatsapp_jid": jid,
        "approval_code": code
    }


def approve_connection(jid, code):

    try:
        with connect() as db:

            row = db.execute("""
                SELECT * FROM conversations
                WHERE whatsapp_jid = ?
                  AND consent_hash = ?
                  AND status = 'pending'
                  AND expires_at >= ?
            """, (
                jid,
                digest(code),
                int(time.time())
            )).fetchone()

            if not row:
                return False

            result = db.execute("""
                UPDATE conversations
                SET status = 'approved',
                    consent_hash = NULL,
                    expires_at = NULL
                WHERE id = ?
                  AND status = 'pending'
            """, (row["id"],))

            if result.rowcount != 1:
                return False

            db.execute("""
                INSERT INTO active_conversations
                VALUES (?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET
                    conversation_id = excluded.conversation_id
            """, (
                row["telegram_id"],
                row["id"]
            ))

        return True

    except sqlite3.IntegrityError:
        return False


def list_conversations(telegram_id):
    with connect() as db:
        rows = db.execute("""
            SELECT id, whatsapp_jid, status
            FROM conversations
            WHERE telegram_id = ?
            ORDER BY id
        """, (str(telegram_id),)).fetchall()

        return [dict(row) for row in rows]


def select_conversation(telegram_id, conversation_id):

    with connect() as db:
        row = db.execute("""
            SELECT id FROM conversations
            WHERE id = ?
              AND telegram_id = ?
              AND status = 'approved'
        """, (
            conversation_id,
            str(telegram_id)
        )).fetchone()

        if not row:
            return False

        db.execute("""
            INSERT INTO active_conversations
            VALUES (?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                conversation_id = excluded.conversation_id
        """, (
            str(telegram_id),
            conversation_id
        ))

        return True


def get_active_conversation(telegram_id):

    with connect() as db:
        row = db.execute("""
            SELECT conversations.*
            FROM active_conversations
            JOIN conversations
              ON conversations.id =
                 active_conversations.conversation_id
            WHERE active_conversations.telegram_id = ?
              AND conversations.telegram_id = ?
              AND conversations.status = 'approved'
        """, (
            str(telegram_id),
            str(telegram_id)
        )).fetchone()

        return dict(row) if row else None


def find_whatsapp_conversation(jid):

    with connect() as db:
        row = db.execute("""
            SELECT * FROM conversations
            WHERE whatsapp_jid = ?
              AND status = 'approved'
        """, (jid,)).fetchone()

        return dict(row) if row else None


def revoke_connection(telegram_id, conversation_id):

    with connect() as db:
        result = db.execute("""
            UPDATE conversations
            SET status = 'revoked',
                consent_hash = NULL,
                expires_at = NULL
            WHERE id = ?
              AND telegram_id = ?
        """, (
            conversation_id,
            str(telegram_id)
        ))

        db.execute("""
            DELETE FROM active_conversations
            WHERE telegram_id = ?
              AND conversation_id = ?
        """, (
            str(telegram_id),
            conversation_id
        ))

        return result.rowcount == 1
