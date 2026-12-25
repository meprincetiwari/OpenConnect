class TopicRegistry:
    def __init__(self, database):
        self.database = database

    def initialize(self):
        with self.database.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS conversation_topics (
                telegram_chat_id TEXT NOT NULL,
                thread_id INTEGER NOT NULL CHECK(thread_id > 1),
                session_id TEXT NOT NULL UNIQUE REFERENCES customer_sessions(session_id),
                title TEXT NOT NULL,
                PRIMARY KEY(telegram_chat_id, thread_id))""")

    def register(self, owner, session, thread, title):
        if type(thread) is not int or thread <= 1:
            raise ValueError("Invalid topic")
        with self.database.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT 1 FROM customer_sessions WHERE session_id=? AND telegram_chat_id=? AND status='authenticated'", (session, str(owner))).fetchone()
            if not row:
                raise PermissionError("Unauthorized session")
            db.execute("INSERT INTO conversation_topics VALUES (?, ?, ?, ?)", (str(owner), thread, session, title))

    def resolve(self, owner, thread):
        if type(thread) is not int or thread <= 1:
            return None
        with self.database.connection() as db:
            row = db.execute("""SELECT t.session_id FROM conversation_topics t JOIN customer_sessions s ON s.session_id=t.session_id AND s.telegram_chat_id=t.telegram_chat_id WHERE t.telegram_chat_id=? AND t.thread_id=? AND s.status='authenticated'""", (str(owner), thread)).fetchone()
            return row[0] if row else None

    def thread(self, owner, session):
        with self.database.connection() as db:
            row = db.execute("""SELECT t.thread_id FROM conversation_topics t JOIN customer_sessions s ON s.session_id=t.session_id AND s.telegram_chat_id=t.telegram_chat_id WHERE t.telegram_chat_id=? AND t.session_id=? AND s.status='authenticated'""", (str(owner), session)).fetchone()
            return row[0] if row else None
