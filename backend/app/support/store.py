import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class SupportStore:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY,
                    visitor_key TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY,
                    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
                    sender TEXT NOT NULL CHECK (sender IN ('visitor', 'agent')),
                    client_id TEXT NOT NULL,
                    body TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    UNIQUE (conversation_id, sender, client_id)
                );
                CREATE TABLE IF NOT EXISTS knowledge_articles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS knowledge_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    article_id INTEGER NOT NULL REFERENCES knowledge_articles(id) ON DELETE CASCADE,
                    excerpt TEXT NOT NULL,
                    embedding TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS knowledge_chunks_article ON knowledge_chunks (article_id);
                CREATE INDEX IF NOT EXISTS messages_thread ON messages (conversation_id, id);
                CREATE INDEX IF NOT EXISTS conversations_queue ON conversations (status, updated_at DESC, id DESC);
            """)

    def initialize_site_conversations(self):
        # Older previews stored website and demo conversations in this table.
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(conversations)")}
            if "site_id" not in columns:
                connection.execute("ALTER TABLE conversations ADD COLUMN site_id INTEGER")

    def inbox(self, status, offset):
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT c.id, c.status, c.updated_at, (
                    SELECT m.body FROM messages m WHERE m.conversation_id = c.id
                    ORDER BY m.id DESC LIMIT 1
                ) AS preview
                FROM conversations c WHERE c.site_id IS NULL AND c.status = ?
                ORDER BY c.updated_at DESC, c.id DESC LIMIT 51 OFFSET ?
            """, (status, offset)).fetchall()
            return {"conversations": [dict(row) for row in rows[:50]], "has_more": len(rows) > 50}

    def thread(self, after, *, conversation_id=None, visitor_key=None):
        with self.connect() as connection:
            connection.execute("BEGIN")
            conversation = self._find(connection, conversation_id, visitor_key)
            if conversation is None:
                return None
            rows = connection.execute("""
                SELECT id, sender, body, created_at FROM messages
                WHERE conversation_id = ? AND id > ? ORDER BY id LIMIT 201
            """, (conversation["id"], after)).fetchall()
            return {
                "conversation": dict(conversation),
                "messages": [dict(row) for row in rows[:200]],
                "has_more": len(rows) > 200,
            }

    def send(self, sender, client_id, body, *, conversation_id=None, visitor_key=None):
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if visitor_key is not None:
                connection.execute("""
                    INSERT INTO conversations (visitor_key) VALUES (?)
                    ON CONFLICT (visitor_key) DO NOTHING
                """, (visitor_key,))
            conversation = self._find(connection, conversation_id, visitor_key)
            if conversation is None:
                return "missing", None

            conversation_id = conversation["id"]
            previous = connection.execute("""
                SELECT id, sender, body, created_at FROM messages
                WHERE conversation_id = ? AND sender = ? AND client_id = ?
            """, (conversation_id, sender, client_id)).fetchone()
            if previous is not None:
                if previous["body"] != body:
                    return "conflict", None
                return "ok", dict(previous)
            if conversation["status"] == "resolved":
                return "resolved", None

            message = connection.execute("""
                INSERT INTO messages (conversation_id, sender, client_id, body) VALUES (?, ?, ?, ?)
                RETURNING id, sender, body, created_at
            """, (conversation_id, sender, client_id, body)).fetchone()
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (message["created_at"], conversation_id),
            )
            return "ok", dict(message)

    def set_status(self, conversation_id, status):
        with self.connect() as connection:
            row = connection.execute("""
                UPDATE conversations SET status = ? WHERE id = ? AND site_id IS NULL
                RETURNING id, status, updated_at
            """, (status, conversation_id)).fetchone()
            return dict(row) if row is not None else None

    def articles(self):
        with self.connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT id, title, body FROM knowledge_articles ORDER BY id DESC"
            )]

    def save_article(self, article_id, title, body, chunks, vectors):
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if article_id is None:
                count = connection.execute("SELECT count(*) FROM knowledge_articles").fetchone()[0]
                if count >= 200:
                    return "limit", None
                article = connection.execute(
                    "INSERT INTO knowledge_articles (title, body) VALUES (?, ?) RETURNING id, title, body",
                    (title, body),
                ).fetchone()
            else:
                article = connection.execute(
                    "UPDATE knowledge_articles SET title = ?, body = ? WHERE id = ? RETURNING id, title, body",
                    (title, body, article_id),
                ).fetchone()
                if article is None:
                    return "missing", None
                connection.execute("DELETE FROM knowledge_chunks WHERE article_id = ?", (article_id,))

            connection.executemany(
                "INSERT INTO knowledge_chunks (article_id, excerpt, embedding) VALUES (?, ?, ?)",
                [(article["id"], chunk, json.dumps(vector)) for chunk, vector in zip(chunks, vectors, strict=True)],
            )
            return "ok", dict(article)

    def delete_article(self, article_id):
        with self.connect() as connection:
            return bool(connection.execute("DELETE FROM knowledge_articles WHERE id = ?", (article_id,)).rowcount)

    def knowledge_chunks(self):
        with self.connect() as connection:
            return connection.execute("""
                SELECT c.id, a.title, c.excerpt, c.embedding
                FROM knowledge_chunks c JOIN knowledge_articles a ON a.id = c.article_id
            """).fetchall()

    def draft_context(self, conversation_id):
        with self.connect() as connection:
            connection.execute("BEGIN")
            conversation = self._find(connection, conversation_id, None)
            if conversation is None:
                return None
            messages = connection.execute("""
                SELECT sender, substr(body, 1, 1200) AS body
                FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 6
            """, (conversation_id,)).fetchall()
            return conversation["status"], [dict(row) for row in reversed(messages)]

    @staticmethod
    def _find(connection, conversation_id, visitor_key):
        if visitor_key is not None:
            return connection.execute("""
                SELECT id, status, updated_at FROM conversations WHERE visitor_key = ? AND site_id IS NULL
            """, (visitor_key,)).fetchone()
        return connection.execute("""
            SELECT id, status, updated_at FROM conversations WHERE id = ? AND site_id IS NULL
        """, (conversation_id,)).fetchone()
