import hashlib
import json
import secrets
from time import time

from psycopg.types.json import Jsonb

from app.core.ulid import new_ulid


class SiteStore:
    def __init__(self, database):
        self.database = database

    @staticmethod
    def _has_website_capacity(connection, owner_id):
        count = connection.execute("""
            SELECT count(*) AS total FROM indexed_sites WHERE owner_id = %s AND deleted_at IS NULL
        """, (owner_id,)).fetchone()
        return count["total"] < 30

    def create(self, owner_id, name, origin):
        public_key = "site_" + secrets.token_urlsafe(18)
        with self.database.connection() as connection:
            connection.execute("SELECT id FROM accounts WHERE id = %s FOR UPDATE", (owner_id,))
            if not self._has_website_capacity(connection, owner_id):
                return None
            return connection.execute("""
                INSERT INTO indexed_sites (owner_id, name, origin, public_key, ulid)
                VALUES (%s, %s, %s, %s, %s) RETURNING *
            """, (owner_id, name, origin, public_key, new_ulid())).fetchone()

    def owner_site(self, owner_id, site_ulid):
        with self.database.connection() as connection:
            return connection.execute(
                "SELECT * FROM indexed_sites WHERE owner_id = %s AND ulid = %s AND deleted_at IS NULL",
                (owner_id, site_ulid)
            ).fetchone()

    def list_sites(self, owner_id, *, deleted=False):
        with self.database.connection() as connection:
            return connection.execute(
                """SELECT * FROM indexed_sites WHERE owner_id = %s
                AND (deleted_at IS NOT NULL) = %s ORDER BY id""", (owner_id, deleted)
            ).fetchall()

    def soft_delete(self, owner_id, site_ulid):
        with self.database.connection() as connection:
            site = connection.execute("""
                UPDATE indexed_sites SET deleted_at = COALESCE(deleted_at, now()),
                    status = CASE WHEN status <> 'running' THEN status WHEN page_count > 0 THEN 'ready' ELSE 'idle' END,
                    job_id = NULL, started_at = 0
                WHERE owner_id = %s AND ulid = %s RETURNING id
            """, (owner_id, site_ulid)).fetchone()
            return site is not None

    def restore(self, owner_id, site_ulid):
        with self.database.connection() as connection:
            connection.execute("SELECT id FROM accounts WHERE id = %s FOR UPDATE", (owner_id,))
            site = connection.execute("""
                SELECT * FROM indexed_sites WHERE owner_id = %s AND ulid = %s FOR UPDATE
            """, (owner_id, site_ulid)).fetchone()
            if not site:
                return "missing", None
            if site["deleted_at"] is None:
                return "restored", site
            if not self._has_website_capacity(connection, owner_id):
                return "limited", None
            restored = connection.execute("""
                UPDATE indexed_sites SET deleted_at = NULL WHERE id = %s RETURNING *
            """, (site["id"],)).fetchone()
            return "restored", restored

    def claim_legacy_site(self, owner_id, key):
        digest = hashlib.sha256(key.encode()).hexdigest()
        with self.database.connection() as connection:
            return connection.execute("""
                UPDATE indexed_sites SET owner_id = %s, legacy_owner_digest = NULL
                WHERE legacy_owner_digest = %s AND owner_id IS NULL RETURNING *
            """, (owner_id, digest)).fetchone()

    def public_site(self, public_key):
        with self.database.connection() as connection:
            return connection.execute("""
                SELECT s.id, s.name, s.origin, w.settings
                FROM indexed_sites s LEFT JOIN site_widget_settings w ON w.site_id = s.id
                WHERE s.public_key = %s AND s.deleted_at IS NULL
            """, (public_key,)).fetchone()

    def widget_settings(self, site_id):
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT settings FROM site_widget_settings WHERE site_id = %s", (site_id,)
            ).fetchone()
        return row["settings"] if row else {}

    def save_widget_settings(self, site_id, settings):
        with self.database.connection() as connection:
            return connection.execute("""
                INSERT INTO site_widget_settings (site_id, settings) VALUES (%s, %s)
                ON CONFLICT (site_id) DO UPDATE SET settings = site_widget_settings.settings || excluded.settings
                RETURNING settings
            """, (site_id, Jsonb(settings))).fetchone()["settings"]

    def faqs(self, site_id):
        with self.database.connection() as connection:
            return [dict(row) for row in connection.execute("""
                SELECT id, question, answer FROM site_faqs WHERE site_id = %s ORDER BY id DESC
            """, (site_id,))]

    def save_faq(self, site_id, faq_id, question, answer, embedding, profile):
        with self.database.connection() as connection:
            connection.execute("SELECT id FROM indexed_sites WHERE id = %s FOR UPDATE", (site_id,))
            if faq_id is None:
                count = connection.execute("SELECT count(*) AS total FROM site_faqs WHERE site_id = %s", (site_id,))
                if count.fetchone()["total"] >= 100:
                    return "limited", None
                row = connection.execute("""
                    INSERT INTO site_faqs (site_id, question, answer, embedding, embedding_profile) VALUES (%s, %s, %s, %s::public.vector, %s)
                    RETURNING id, question, answer
                """, (site_id, question, answer, json.dumps(embedding), profile)).fetchone()
            else:
                row = connection.execute("""
                    UPDATE site_faqs SET question = %s, answer = %s, embedding = %s::public.vector, embedding_profile = %s
                    WHERE id = %s AND site_id = %s RETURNING id, question, answer
                """, (question, answer, json.dumps(embedding), profile, faq_id, site_id)).fetchone()
            return ("saved", dict(row)) if row else ("missing", None)

    def delete_faq(self, site_id, faq_id):
        with self.database.connection() as connection:
            return bool(connection.execute(
                "DELETE FROM site_faqs WHERE site_id = %s AND id = %s", (site_id, faq_id)
            ).rowcount)

    def start_crawl(self, site_id):
        now = int(time())
        job_id = secrets.token_urlsafe(18)
        with self.database.connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(81023002)")
            active_count = connection.execute(
                "SELECT count(*) AS total FROM indexed_sites WHERE deleted_at IS NULL AND status = 'running' AND started_at > %s",
                (now - 480,),
            ).fetchone()
            if active_count["total"] >= 2:
                return None
            job = connection.execute("""
                UPDATE indexed_sites SET status = 'running', job_id = %s, started_at = %s, error = NULL
                WHERE id = %s AND deleted_at IS NULL AND started_at <= %s
                AND (status != 'running' OR started_at <= %s) RETURNING job_id
            """, (job_id, now, site_id, now - 30, now - 480)).fetchone()
            return job["job_id"] if job else None

    def finish_crawl(self, site_id, job_id, pages, chunks, profile):
        with self.database.connection() as connection:
            job = connection.execute("""
                UPDATE indexed_sites
                SET status = 'ready', indexed_at = %s, page_count = %s, job_id = NULL
                WHERE id = %s AND deleted_at IS NULL AND job_id = %s RETURNING id
            """, (int(time()), len(pages), site_id, job_id)).fetchone()
            if job is None:
                return
            connection.execute("DELETE FROM site_chunks WHERE site_id = %s", (site_id,))
            connection.cursor().executemany("""
                INSERT INTO site_chunks (site_id, url, title, excerpt, embedding, embedding_profile) VALUES (%s, %s, %s, %s, %s::public.vector, %s)
            """, [(site_id, page.url, page.title, excerpt, json.dumps(vector), profile) for page, excerpt, vector in chunks])

    def fail_crawl(self, site_id, job_id, message):
        with self.database.connection() as connection:
            connection.execute("""
                UPDATE indexed_sites SET status = 'error', error = %s, job_id = NULL
                WHERE id = %s AND deleted_at IS NULL AND job_id = %s
            """, (message, site_id, job_id))

    def charge_answer(self, site_id):
        hour = int(time()) // 3600
        with self.database.connection() as connection:
            return connection.execute("""
                UPDATE indexed_sites
                SET answer_count = CASE WHEN answer_hour = %s THEN answer_count + 1 ELSE 1 END, answer_hour = %s
                WHERE id = %s AND deleted_at IS NULL AND (answer_hour <> %s OR answer_count < 60)
                RETURNING id
            """, (hour, hour, site_id, hour)).fetchone() is not None

    def relevant_chunks(self, site_id, profile, query):
        with self.database.connection() as connection:
            rows = connection.execute("""
                WITH candidates AS (
                    SELECT title, url, excerpt, embedding FROM site_chunks
                    WHERE site_id = %(site)s AND embedding_profile = %(profile)s
                    UNION ALL
                    SELECT question AS title, NULL AS url, answer AS excerpt, embedding FROM site_faqs
                    WHERE site_id = %(site)s AND embedding_profile = %(profile)s
                    UNION ALL
                    SELECT d.title || ' · p. ' || c.page, NULL, c.excerpt, c.embedding
                    FROM site_documents d JOIN site_document_chunks c ON c.document_id = d.id
                    WHERE d.site_id = %(site)s
                    AND d.embedding_profile = %(profile)s AND d.indexed_at IS NOT NULL
                ), ranked AS (
                    SELECT title, url, excerpt,
                        CASE WHEN public.vector_dims(embedding) = public.vector_dims(%(query)s::public.vector)
                             THEN embedding OPERATOR(public.<=>) %(query)s::public.vector END AS distance
                    FROM candidates
                )
                SELECT title, url, excerpt FROM ranked WHERE distance <= 0.45 ORDER BY distance LIMIT 5
            """, {"site": site_id, "profile": profile, "query": json.dumps(query)})
            return [{"id": index, **row} for index, row in enumerate(rows, start=1)]

    def indexed_pages(self, site_id):
        with self.database.connection() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT url, min(title) AS title, count(*) AS chunks FROM site_chunks WHERE site_id = %s GROUP BY url ORDER BY url",
                (site_id,),
            )]

    def has_knowledge(self, site_id, profile):
        with self.database.connection() as connection:
            return connection.execute("""
                SELECT EXISTS (SELECT 1 FROM site_chunks WHERE site_id = %s AND embedding_profile = %s)
                OR EXISTS (SELECT 1 FROM site_faqs WHERE site_id = %s AND embedding_profile = %s)
                OR EXISTS (SELECT 1 FROM site_documents WHERE site_id = %s AND embedding_profile = %s
                           AND indexed_at IS NOT NULL) AS ready
            """, (site_id, profile, site_id, profile, site_id, profile)).fetchone()["ready"]

    def platform_totals(self):
        with self.database.connection() as connection:
            return connection.execute("""
                SELECT count(*) AS websites,
                       count(*) FILTER (WHERE page_count > 0) AS indexed_websites,
                       (SELECT count(*) FROM accounts) AS accounts
                FROM indexed_sites WHERE deleted_at IS NULL
            """).fetchone()
