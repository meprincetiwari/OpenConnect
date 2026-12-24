import sqlite3
import secrets
import hashlib
import time
import re
from pathlib import Path


DB_PATH = Path(__file__).parent / "contacts.db"


def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def initialize():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id TEXT NOT NULL,
                whatsapp_jid TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'pending',
                approval_hash TEXT,
                expires_at INTEGER,
                created_at INTEGER NOT NULL
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS active_contacts (
                telegram_id TEXT PRIMARY KEY,
                contact_id INTEGER NOT NULL
            )
        """)

    DB_PATH.chmod(0o600)


def normalize_number(number):

    number = re.sub(r"[\s+\-]", "", number)

    if not re.fullmatch(r"[1-9][0-9]{7,14}", number):
        raise ValueError("Invalid international phone number")

    return f"{number}@s.whatsapp.net"


def hash_code(code):
    return hashlib.sha256(code.encode()).hexdigest()


def create_request(telegram_id, jid):

    code = secrets.token_urlsafe(12)
    now = int(time.time())

    with connect() as db:

        existing = db.execute("""
            SELECT * FROM contacts
            WHERE whatsapp_jid = ?
        """, (jid,)).fetchone()

        if existing:
            if existing["telegram_id"] != telegram_id:
                raise ValueError("Contact already assigned")

            if existing["status"] == "approved":
                raise ValueError("Contact already approved")

        db.execute("""
            INSERT INTO contacts (
                telegram_id,
                whatsapp_jid,
                status,
                approval_hash,
                expires_at,
                created_at
            )
            VALUES (?, ?, 'pending', ?, ?, ?)
            ON CONFLICT(whatsapp_jid) DO UPDATE SET
                status = 'pending',
                approval_hash = excluded.approval_hash,
                expires_at = excluded.expires_at
        """, (
            telegram_id,
            jid,
            hash_code(code),
            now + 600,
            now
        ))

    return code


def approve(jid, code):

    with connect() as db:

        result = db.execute("""
            UPDATE contacts
            SET status = 'approved',
                approval_hash = NULL,
                expires_at = NULL
            WHERE whatsapp_jid = ?
              AND approval_hash = ?
              AND status = 'pending'
              AND expires_at >= ?
        """, (
            jid,
            hash_code(code),
            int(time.time())
        ))

        return result.rowcount == 1


def get_contact(jid):

    with connect() as db:
        return db.execute("""
            SELECT * FROM contacts
            WHERE whatsapp_jid = ?
              AND status = 'approved'
        """, (jid,)).fetchone()


def list_contacts(telegram_id):

    with connect() as db:
        return db.execute("""
            SELECT id, whatsapp_jid, status
            FROM contacts
            WHERE telegram_id = ?
            ORDER BY id
        """, (telegram_id,)).fetchall()


def select_contact(telegram_id, contact_id):

    with connect() as db:

        row = db.execute("""
            SELECT id FROM contacts
            WHERE id = ?
              AND telegram_id = ?
              AND status = 'approved'
        """, (contact_id, telegram_id)).fetchone()

        if not row:
            return False

        db.execute("""
            INSERT INTO active_contacts
            VALUES (?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                contact_id = excluded.contact_id
        """, (telegram_id, contact_id))

        return True


def active_contact(telegram_id):

    with connect() as db:
        return db.execute("""
            SELECT contacts.*
            FROM active_contacts
            JOIN contacts
              ON contacts.id = active_contacts.contact_id
            WHERE active_contacts.telegram_id = ?
              AND contacts.telegram_id = ?
              AND contacts.status = 'approved'
        """, (telegram_id, telegram_id)).fetchone()


def revoke(telegram_id, contact_id):

    with connect() as db:

        result = db.execute("""
            UPDATE contacts
            SET status = 'revoked',
                approval_hash = NULL,
                expires_at = NULL
            WHERE id = ? AND telegram_id = ?
        """, (contact_id, telegram_id))

        db.execute("""
            DELETE FROM active_contacts
            WHERE telegram_id = ?
              AND contact_id = ?
        """, (telegram_id, contact_id))

        return result.rowcount == 1


initialize()
