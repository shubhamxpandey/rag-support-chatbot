import hashlib
import os
import sqlite3
import tempfile
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import connect, sql
from psycopg.conninfo import make_conninfo
from pymongo import MongoClient

from app.main import app
from scripts.migrate_sqlite import migrate
from app.sites.chat_store import REPLY_LEASE_SECONDS
from app.sites.crawler import CrawlError, Fetched, Page, crawl_site, public_address, sitemap_locations
from app.support.knowledge import Draft, KnowledgeUnavailable
from app.support.routes import support_assist


class FakeAssist:
    async def embed(self, texts, task):
        return [[1.0, 0.0] if "refund" in text.lower() else [0.0, 1.0] for text in texts]

    async def rewrite_question(self, question, history):
        if question == "How long do I have?":
            return history[-1]["question"]
        return question

    async def answer(self, question, sources):
        return Draft(reply=sources[0]["excerpt"], source_ids=[sources[0]["id"]])


class SiteFlowTests(unittest.TestCase):
    def setUp(self):
        postgres = os.getenv("TEST_DATABASE_URL")
        mongodb = os.getenv("TEST_MONGODB_URI")
        if not postgres or not mongodb:
            self.skipTest("Set TEST_DATABASE_URL and TEST_MONGODB_URI for database integration tests.")
        stack = ExitStack()
        self.addCleanup(stack.close)
        namespace = f"test_{uuid4().hex}"
        with connect(postgres, autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(namespace)))

        def drop_schema():
            with connect(postgres, autocommit=True) as connection:
                connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(namespace)))

        stack.callback(drop_schema)
        mongo = stack.enter_context(MongoClient(mongodb))
        stack.callback(mongo.drop_database, namespace)
        stack.enter_context(patch.dict(os.environ, {
            "DATABASE_URL": make_conninfo(postgres, options=f"-csearch_path={namespace}"),
            "MONGODB_URI": mongodb,
            "MONGODB_DATABASE": namespace,
            "ACCOUNT_COOKIE_SECURE": "false",
            "SITE_WIDGET_ORIGIN": "https://chat.example.com",
        }))
        stack.enter_context(patch.dict(app.dependency_overrides, {support_assist: FakeAssist}))

    @staticmethod
    def auth(key):
        return {"Authorization": f"Bearer {key}"}

    def sign_up(self, client, email):
        result = client.post("/account/signup", json={"email": email, "password": "a-test-password-long"})
        self.assertEqual(result.status_code, 201, result.text)
        cookie = result.cookies["website_assistant_session"]
        client.cookies.clear()
        return {"Cookie": f"website_assistant_session={cookie}"}

    def create_site(self, client, host, owner=None):
        owner = owner or self.sign_up(client, f"owner@{host}")
        result = client.post("/sites/admin", headers=owner, json={
            "name": host,
            "url": f"https://{host}/some-page",
        })
        self.assertEqual(result.status_code, 201, result.text)
        site = result.json()
        return {"site": site, "owner": owner, "admin": f"/sites/admin/{site['id']}"}

    def test_owner_account_sign_in_and_out(self):
        with TestClient(app) as client:
            owner = self.sign_up(client, "owner@example.com")
            first = self.create_site(client, "alpha.example.com", owner)
            second = self.create_site(client, "beta.example.com", owner)
            listing = client.get("/sites/admin", headers=owner).json()["sites"]
            self.assertEqual([site["id"] for site in listing], [first["site"]["id"], second["site"]["id"]])
            self.assertEqual(client.post("/account/logout", headers=owner).status_code, 200)
            self.assertEqual(client.get("/sites/admin", headers=owner).status_code, 401)
            result = client.post("/account/login", json={"email": "OWNER@example.com", "password": "a-test-password-long"})
            self.assertEqual(result.status_code, 200)
            self.assertIn("httponly", result.headers["set-cookie"].lower())
            self.assertEqual(len(client.get("/sites/admin").json()["sites"]), 2)
            response = client.post("/sites/admin", headers={"Origin": "https://untrusted.example.com"}, json={
                "name": "Other", "url": "https://other.example.com",
            })
            self.assertEqual(response.status_code, 403)

    def test_migration_preserves_widget_id_and_chat_and_allows_one_time_claim(self):
        visitor = str(uuid4())
        visitor_digest = hashlib.sha256(bytes.fromhex(visitor.replace("-", ""))).hexdigest()
        old_key = "pilot-dashboard-key"
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "pilot.sqlite3"
            with closing(sqlite3.connect(source)) as connection, connection:
                connection.executescript("""
                    CREATE TABLE indexed_sites (id INTEGER PRIMARY KEY, name TEXT, origin TEXT, public_key TEXT,
                        owner_digest TEXT, status TEXT, error TEXT, page_count INTEGER, indexed_at INTEGER);
                    CREATE TABLE site_conversations (id INTEGER PRIMARY KEY, site_id INTEGER, visitor_digest TEXT);
                    CREATE TABLE site_turns (id INTEGER PRIMARY KEY, conversation_id INTEGER, client_id TEXT,
                        question TEXT, reply TEXT, sources TEXT, outcome TEXT, started_at INTEGER, created_at INTEGER);
                """)
                connection.execute(
                    "INSERT INTO indexed_sites VALUES (7, 'Pilot', 'https://pilot.example.com', 'site_pilot', ?, 'ready', NULL, 1, 1000)",
                    (hashlib.sha256(old_key.encode()).hexdigest(),),
                )
                connection.execute("INSERT INTO site_conversations VALUES (3, 7, ?)", (visitor_digest,))
                connection.execute("""
                    INSERT INTO site_turns VALUES (
                        8, 3, ?, 'Refunds?', 'Within 30 days.', '[]', 'answered', 1000, 1000
                    )
                """, (str(uuid4()),))
            self.assertEqual(migrate(source)["turns"], 1)

        with TestClient(app) as client:
            public = "/sites/public/site_pilot"
            embed = {**self.auth(visitor), "X-Embed-Origin": "https://pilot.example.com"}
            self.assertEqual(client.get(f"{public}/conversation", headers=embed).json()["turns"][0]["id"], 8)
            owner = self.sign_up(client, "pilot-owner@example.com")
            self.assertEqual(client.get("/sites/admin/7", headers=owner).status_code, 404)
            claimed = client.post("/sites/admin/claim", headers=owner, json={"key": old_key})
            self.assertEqual(claimed.json()["public_key"], "site_pilot")
            self.assertEqual(client.post("/sites/admin/claim", headers=owner, json={"key": old_key}).status_code, 404)
            self.assertEqual(client.get("/sites/admin/7/conversations/3", headers=owner).json()["turns"][0]["reply"], "Within 30 days.")
            self.assertGreater(self.create_site(client, "new.example.com", owner)["site"]["id"], 7)

    def test_standalone_api_does_not_mount_legacy_routes(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/health").json()["message"], "Website Assistant API is running")
            self.assertEqual(client.post("/test-ai").status_code, 404)
            self.assertEqual(client.get("/test-todos").status_code, 404)
            self.assertEqual(client.get("/support/agent/conversations").status_code, 404)

    def test_site_setup_background_index_and_isolated_public_answers(self):
        def crawl(origin, public_key, widget_url):
            self.assertTrue(public_key.startswith("site_"))
            self.assertEqual(widget_url, "https://chat.example.com/support-widget.js")
            return [Page(origin + "/returns", "Refund policy", f"Refund policy for {origin}.")]

        with patch("app.sites.routes.crawl_site", side_effect=crawl), TestClient(app) as client:
            a = self.create_site(client, "alpha.example.com")
            b = self.create_site(client, "beta.example.com")
            self.assertNotEqual(a["owner"], b["owner"])
            self.assertNotEqual(a["site"]["public_key"], b["site"]["public_key"])
            first = a["site"]
            embed = {"X-Embed-Origin": first["origin"]}
            public_path = "/sites/public/" + first["public_key"]
            self.assertEqual(client.get(public_path, headers=embed).json()["ready"], False)
            self.assertEqual(client.post(public_path + "/answer", headers=embed, json={"message": "Refund?"}).status_code, 409)
            self.assertEqual(client.get(a["admin"], headers=self.auth(first["public_key"])).status_code, 401)

            for item in (a, b):
                owner = item["owner"]
                self.assertEqual(client.post(f"{item['admin']}/crawl", headers=owner).status_code, 202)
                dashboard = client.get(item["admin"], headers=owner).json()
                self.assertEqual(dashboard["status"], "ready")
                self.assertEqual(dashboard["pages"][0]["url"], item["site"]["origin"] + "/returns")

            self.assertTrue(client.get(public_path, headers=embed).json()["ready"])
            answer = client.post(public_path + "/answer", headers=embed, json={"message": "What is the refund policy?"}).json()
            self.assertIn("alpha.example.com", answer["reply"])
            self.assertNotIn("beta.example.com", answer["reply"])
            self.assertEqual(answer["sources"][0]["url"], first["origin"] + "/returns")
            unknown = client.post(public_path + "/answer", headers=embed, json={"message": "Do you sell hats?"}).json()
            self.assertEqual(unknown["sources"], [])
            self.assertEqual(client.get(public_path, headers={"X-Embed-Origin": "https://beta.example.com"}).status_code, 404)

    def test_ai_chat_restores_citations_and_isolates_visitor_and_owner(self):
        with TestClient(app) as client:
            alpha = self.create_site(client, "alpha.example.com")
            beta = self.create_site(client, "beta.example.com")
            owner = alpha["owner"]
            site = alpha["site"]
            public = f"/sites/public/{site['public_key']}"
            headers = {**self.auth(str(uuid4())), "X-Embed-Origin": site["origin"]}

            widget = {"title": "Alpha help", "accent_color": "#334155", "suggestions": ["Refunds?"]}
            self.assertEqual(client.put(f"{alpha['admin']}/widget", headers=owner, json=widget).status_code, 200)
            self.assertEqual(client.get(public, headers=headers).json()["widget"]["title"], "Alpha help")
            faq = {"question": "Refund policy?", "answer": "Refunds are available within 14 days."}
            self.assertEqual(client.post(f"{alpha['admin']}/faqs", headers=owner, json=faq).status_code, 201)
            self.assertTrue(client.get(public, headers=headers).json()["ready"])
            self.assertEqual(client.get(f"{beta['admin']}/faqs", headers=beta["owner"]).json()["faqs"], [])

            def send(question):
                payload = {"client_id": str(uuid4()), "message": question}
                first = client.post(f"{public}/messages", headers=headers, json=payload)
                self.assertEqual(first.status_code, 200)
                self.assertEqual(client.post(f"{public}/messages", headers=headers, json=payload).json(), first.json())
                changed = client.post(f"{public}/messages", headers=headers, json={**payload, "message": "Changed"})
                self.assertEqual(changed.status_code, 409)
                return first.json()

            first = send("What is the refund policy?")
            follow_up = send("How long do I have?")
            unknown = send("Do you sell hats?")
            self.assertEqual(first["reply"], faq["answer"])
            self.assertEqual(follow_up["sources"], [{"title": faq["question"], "url": None}])
            self.assertEqual(follow_up["reply"], faq["answer"])
            self.assertEqual(unknown["status"], "unanswered")
            self.assertEqual(client.get(f"{public}/conversation", headers=headers).json()["turns"], [first, follow_up, unknown])
            other_visitor = {**headers, **self.auth(str(uuid4()))}
            self.assertEqual(client.get(f"{public}/conversation", headers=other_visitor).json()["turns"], [])
            self.assertEqual(client.get(f"{public}/conversation", headers={
                **headers, "X-Embed-Origin": beta["site"]["origin"],
            }).status_code, 404)

            queue = client.get(f"{alpha['admin']}/conversations?unanswered=true", headers=owner).json()["conversations"]
            self.assertEqual([item["question"] for item in queue], ["Do you sell hats?"])
            thread = f"{alpha['admin']}/conversations/{queue[0]['id']}"
            self.assertEqual(client.get(thread, headers=owner).json()["turns"], [first, follow_up, unknown])
            self.assertEqual(client.get(thread, headers=beta["owner"]).status_code, 404)

    def test_failed_ai_request_can_retry_the_same_turn(self):
        class UnavailableAssist(FakeAssist):
            async def answer(self, question, sources):
                raise KnowledgeUnavailable("Test provider failure")

        with TestClient(app) as client:
            alpha = self.create_site(client, "alpha.example.com")
            site = alpha["site"]
            owner = alpha["owner"]
            public = f"/sites/public/{site['public_key']}"
            headers = {**self.auth(str(uuid4())), "X-Embed-Origin": site["origin"]}
            faq = {"question": "Refunds?", "answer": "Contact us for a refund."}
            self.assertEqual(client.post(f"{alpha['admin']}/faqs", headers=owner, json=faq).status_code, 201)
            payload = {"client_id": str(uuid4()), "message": "Refunds?"}
            with patch.dict(app.dependency_overrides, {support_assist: UnavailableAssist}):
                self.assertEqual(client.post(f"{public}/messages", headers=headers, json=payload).status_code, 502)
            failed = client.get(f"{public}/conversation", headers=headers).json()["turns"]
            self.assertEqual([turn["status"] for turn in failed], ["failed"])
            response = client.post(f"{public}/messages", headers=headers, json=payload)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["id"], failed[0]["id"])
            self.assertEqual(response.json()["reply"], faq["answer"])

    def test_reply_lease_rejects_parallel_turns_and_discards_expired_attempt(self):
        with TestClient(app) as client:
            site = self.create_site(client, "lease.example.com")
            site_id = site["site"]["id"]
            chats = app.state.chat_store
            visitor = str(uuid4())
            client_id = str(uuid4())
            answer = {"reply": "Refunds are available.", "sources": [{"title": "Refunds", "url": None}]}
            with patch("app.sites.chat_store.time", return_value=1000):
                status, (turn_id, original, _) = chats.start_turn(site_id, visitor, client_id, "Refunds?")
                self.assertEqual(status, "started")
                self.assertEqual(chats.start_turn(site_id, visitor, str(uuid4()), "Another question?")[0], "pending")

            with patch("app.sites.chat_store.time", return_value=1001 + REPLY_LEASE_SECONDS):
                status, (retry_id, retry_attempt, _) = chats.start_turn(site_id, visitor, client_id, "Refunds?")
                self.assertEqual((status, retry_id), ("started", turn_id))
                self.assertIsNone(chats.finish_turn(turn_id, original, answer))
                self.assertEqual(chats.finish_turn(turn_id, retry_attempt, answer)["status"], "answered")


class CrawlerTests(unittest.TestCase):
    def test_crawler_discovers_sitemap_and_relative_links_and_respects_robots(self):
        origin = "https://shop.example.com"
        widget = "https://chat.example.com/support-widget.js"
        routes = {
            "/robots.txt": ("text/plain", "User-agent: *\nDisallow: /private\nSitemap: https://shop.example.com/sitemap.xml"),
            "/sitemap.xml": ("text/xml", '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>https://shop.example.com/section.xml</loc></sitemap></sitemapindex>'),
            "/section.xml": ("text/xml", "<urlset><url><loc>https://shop.example.com/help/</loc></url></urlset>"),
            "/": ("text/html", f'<title>Shop</title><script src="{widget}" data-site-key="site_key"></script><nav><a href="/private">Private</a></nav><main>Hello customers.</main>'),
            "/help/": ("text/html", '<title>Help</title><main>Help center content. <a href="shipping">Shipping</a><a href="/noindex">Archive</a></main>'),
            "/help/shipping": ("text/html", "<main>Shipping takes two days.</main>"),
            "/noindex": ("text/html", '<meta name="robots" content="noindex"><main>Archived content.</main>'),
        }
        accessed = []

        class Fetcher:
            deadline = float("inf")

            def __init__(self, target):
                self.origin = target

            def fetch(self, url, allowed=None):
                path = url.removeprefix(self.origin)
                accessed.append(path)
                content_type, body = routes[path]
                return Fetched(200, url, content_type, body)

        with patch("app.sites.crawler.WebsiteFetcher", Fetcher), patch("app.sites.crawler.sleep"):
            pages = crawl_site(origin, "site_key", widget)
            with self.assertRaisesRegex(CrawlError, "Install the generated script"):
                crawl_site(origin, "different_key", widget)
        self.assertEqual([page.url for page in pages], [origin + "/", origin + "/help/", origin + "/help/shipping"])
        self.assertNotIn("/private", accessed)

    def test_private_dns_is_rejected_and_xml_declarations_are_ignored(self):
        mock_entry = (None, None, None, "", ("127.0.0.1", 443))
        with patch("app.sites.crawler.socket.getaddrinfo", return_value=[mock_entry]):
            with self.assertRaises(CrawlError):
                public_address("shop.example.com")
        self.assertEqual(sitemap_locations("<!DOCTYPE urlset><urlset/>"), (False, []))
