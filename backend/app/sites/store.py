import hashlib
import json
import secrets
from time import time


class SiteStore:
    def __init__(self, database):
        self.database = database

    def initialize(self):
        with self.database.connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS indexed_sites (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    public_key TEXT NOT NULL UNIQUE,
                    owner_digest TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL DEFAULT 'idle',
                    error TEXT,
                    job_id TEXT,
                    started_at INTEGER NOT NULL DEFAULT 0,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    indexed_at INTEGER,
                    answer_hour INTEGER NOT NULL DEFAULT 0,
                    answer_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS site_chunks (
                    id INTEGER PRIMARY KEY,
                    site_id INTEGER NOT NULL REFERENCES indexed_sites(id) ON DELETE CASCADE,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    excerpt TEXT NOT NULL,
                    embedding TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS site_chunks_site ON site_chunks (site_id);
            """)

    def create(self, name, origin):
        owner_token = secrets.token_urlsafe(32)
        public_key = "site_" + secrets.token_urlsafe(18)
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT count(*) FROM indexed_sites").fetchone()[0] >= 30:
                return None
            site = connection.execute("""
                INSERT INTO indexed_sites (name, origin, public_key, owner_digest)
                VALUES (?, ?, ?, ?) RETURNING *
            """, (name, origin, public_key, self._digest(owner_token))).fetchone()
            return site, owner_token

    def owner_site(self, owner_token):
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT * FROM indexed_sites WHERE owner_digest = ?", (self._digest(owner_token),)
            ).fetchone()

    def public_site(self, public_key):
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT id, name, origin, page_count FROM indexed_sites WHERE public_key = ?",
                (public_key,),
            ).fetchone()

    def start_crawl(self, site_id):
        now = int(time())
        job_id = secrets.token_urlsafe(18)
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            active_count = connection.execute(
                "SELECT count(*) FROM indexed_sites WHERE status = 'running' AND started_at > ?",
                (now - 480,),
            ).fetchone()[0]
            if active_count >= 2:
                return None
            job = connection.execute("""
                UPDATE indexed_sites SET status = 'running', job_id = ?, started_at = ?, error = NULL
                WHERE id = ? AND started_at <= ?
                AND (status != 'running' OR started_at <= ?) RETURNING job_id
            """, (job_id, now, site_id, now - 30, now - 480)).fetchone()
            return job["job_id"] if job else None

    def finish_crawl(self, site_id, job_id, pages, chunks):
        with self.database.connect() as connection:
            job = connection.execute("""
                UPDATE indexed_sites
                SET status = 'ready', indexed_at = ?, page_count = ?, job_id = NULL
                WHERE id = ? AND job_id = ? RETURNING id
            """, (int(time()), len(pages), site_id, job_id)).fetchone()
            if job is None:
                return
            connection.execute("DELETE FROM site_chunks WHERE site_id = ?", (site_id,))
            connection.executemany("""
                INSERT INTO site_chunks (site_id, url, title, excerpt, embedding) VALUES (?, ?, ?, ?, ?)
            """, [(site_id, page.url, page.title, excerpt, json.dumps(vector)) for page, excerpt, vector in chunks])

    def fail_crawl(self, site_id, job_id, message):
        with self.database.connect() as connection:
            connection.execute("""
                UPDATE indexed_sites SET status = 'error', error = ?, job_id = NULL
                WHERE id = ? AND job_id = ?
            """, (message, site_id, job_id))

    def charge_answer(self, site_id):
        hour = int(time()) // 3600
        with self.database.connect() as connection:
            return connection.execute("""
                UPDATE indexed_sites
                SET answer_count = CASE WHEN answer_hour = ? THEN answer_count + 1 ELSE 1 END, answer_hour = ?
                WHERE id = ? AND (answer_hour != ? OR answer_count < 60)
                RETURNING id
            """, (hour, hour, site_id, hour)).fetchone() is not None

    def chunks(self, site_id):
        with self.database.connect() as connection:
            return connection.execute("""
                SELECT id, title, url, excerpt, embedding FROM site_chunks WHERE site_id = ?
            """, (site_id,)).fetchall()

    def indexed_pages(self, site_id):
        with self.database.connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT DISTINCT url, title FROM site_chunks WHERE site_id = ? ORDER BY url",
                (site_id,),
            )]

    @staticmethod
    def _digest(token):
        return hashlib.sha256(token.encode()).hexdigest()
