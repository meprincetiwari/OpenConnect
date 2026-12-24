from database.conversations import (
    register_user,
    connect
)


def get_user(telegram_id):

    with connect() as db:
        row = db.execute("""
            SELECT * FROM users
            WHERE telegram_id = ?
        """, (str(telegram_id),)).fetchone()

        return dict(row) if row else None


def list_users():

    with connect() as db:
        rows = db.execute("""
            SELECT telegram_id, display_name
            FROM users
            ORDER BY created_at
        """).fetchall()

        return [dict(row) for row in rows]
