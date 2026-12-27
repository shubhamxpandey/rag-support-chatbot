import hashlib
import io
import os
import sqlite3
import tempfile
import unittest
from base64 import b64encode
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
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
            "EMBEDDING_PROVIDER": "gemini",
            "APP_ENCRYPTION_KEY": Fernet.generate_key().decode(),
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
        internal_id = app.state.site_store.public_site(site["public_key"])["id"]
        return {"site": site, "internal_id": internal_id, "owner": owner, "admin": f"/sites/admin/{site['id']}"}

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

    def test_website_uses_a_ulid_without_exposing_its_internal_id(self):
        with TestClient(app) as client:
            info = self.create_site(client, "ulid.example.com")
            owner, site = info["owner"], info["site"]
            stranger = self.sign_up(client, "different-owner@example.com")
            self.assertRegex(site["id"], r"^[0-7][0-9A-HJKMNP-TV-Z]{25}$")
            self.assertIsInstance(info["internal_id"], int)
            self.assertEqual(client.get(info["admin"], headers=owner).json()["id"], site["id"])
            self.assertEqual(client.get(info["admin"], headers=stranger).status_code, 404)
            self.assertEqual(client.get(f"/sites/admin/{info['internal_id']}", headers=owner).status_code, 422)

    def test_admin_roles_settings_and_daily_visit_deduplication(self):
        with TestClient(app) as client:
            owner = self.sign_up(client, "ordinary@example.com")
            other = self.sign_up(client, "admin@example.com")
            site_info = self.create_site(client, "alpha.example.com", owner)
            site = site_info["site"]
            self.assertEqual(client.get("/admin/settings", headers=owner).status_code, 403)
            self.assertEqual(client.get("/admin/stats", headers=owner).status_code, 403)
            self.assertEqual(client.get("/admin/settings").status_code, 401)
            self.assertEqual(client.get("/account/me", headers=other).json()["role"], "user")

            app.state.account_store.set_role("admin@example.com", "admin")
            self.assertEqual(client.get("/account/me", headers=other).json()["role"], "admin")
            default = client.get("/admin/settings", headers=other).json()
            self.assertEqual(default["embedding"]["model"], "gemini-embedding-001")
            self.assertEqual(default["fallback"]["provider"], "openai")
            payload = {"primary": {"provider": "anthropic", "model": "claude-haiku-4-5"},
                       "fallback": {"provider": "xai", "model": "grok-4.7"}}
            self.assertEqual(client.put("/admin/settings", headers=owner, json=payload).status_code, 403)
            self.assertEqual(client.put("/admin/settings", headers=other, json=payload).json(), payload)
            self.assertEqual(client.get("/admin/settings", headers=other).json()["primary"], payload["primary"])
            self.assertEqual(client.get(site_info["admin"], headers=other).status_code, 404)

            visit = f"/sites/public/{site['public_key']}/visit"
            embed = {"X-Embed-Origin": site["origin"]}
            visitor = {**self.auth(str(uuid4())), **embed}
            self.assertEqual(client.post(visit, headers=visitor).status_code, 204)
            self.assertEqual(client.post(visit, headers=visitor).status_code, 204)
            self.assertEqual(client.post(visit, headers={**self.auth(str(uuid4())), **embed}).status_code, 204)
            self.assertEqual(client.post(visit, headers={**visitor, "X-Embed-Origin": "https://wrong.example.com"}).status_code, 404)
            stats = client.get("/admin/stats?days=7", headers=other).json()
            self.assertEqual((stats["websites"], stats["accounts"]), (1, 2))
            self.assertEqual(len(stats["daily_visitors"]), 7)
            self.assertEqual(stats["daily_visitors"][-1]["visitors"], 2)
            self.assertEqual(stats["visitors_in_period"], 2)

            app.state.account_store.set_role("admin@example.com", "user")
            self.assertEqual(client.get("/admin/stats", headers=other).status_code, 403)

    def test_only_super_admin_can_manage_user_and_admin_roles(self):
        with TestClient(app) as client:
            super_admin = self.sign_up(client, "platform-owner@example.com")
            admin = self.sign_up(client, "role-admin@example.com")
            user = self.sign_up(client, "role-user@example.com")
            account_store = app.state.account_store
            account_store.set_role("platform-owner@example.com", "super_admin")
            account_store.set_role("role-admin@example.com", "admin")
            user_id = client.get("/account/me", headers=user).json()["id"]
            super_id = client.get("/account/me", headers=super_admin).json()["id"]
            path = f"/admin/accounts/{user_id}/role"

            self.assertEqual(client.get("/admin/settings", headers=admin).status_code, 200)
            self.assertEqual(client.get("/admin/accounts", headers=admin).status_code, 403)
            self.assertEqual(client.patch(path, headers=admin, json={"role": "admin"}).status_code, 403)
            self.assertEqual(client.patch(path, headers=user, json={"role": "admin"}).status_code, 403)

            accounts = client.get("/admin/accounts", headers=super_admin).json()["accounts"]
            self.assertEqual({account["role"] for account in accounts}, {"super_admin", "admin", "user"})
            self.assertEqual(set(accounts[0]), {"id", "email", "role"})
            self.assertEqual(client.patch(path, headers=super_admin, json={"role": "super_admin"}).status_code, 422)
            self.assertEqual(client.patch(
                f"/admin/accounts/{super_id}/role", headers=super_admin, json={"role": "user"},
            ).status_code, 409)
            self.assertEqual(client.patch(path, headers=super_admin, json={"role": "admin"}).json()["role"], "admin")
            self.assertEqual(client.get("/admin/settings", headers=user).status_code, 200)
            self.assertEqual(client.patch(path, headers=super_admin, json={"role": "user"}).json()["role"], "user")
            self.assertEqual(client.get("/admin/settings", headers=user).status_code, 403)

    def test_embeddings_from_a_different_model_do_not_mix_with_existing_index(self):
        with TestClient(app) as client:
            site_info = self.create_site(client, "embeddings.example.com")
            site = site_info["site"]
            embed = {"X-Embed-Origin": site["origin"]}
            public = f"/sites/public/{site['public_key']}"
            response = client.post(f"{site_info['admin']}/faqs", headers=site_info["owner"],
                                   json={"question": "Refund policy?", "answer": "Within 30 days."})
            self.assertEqual(response.status_code, 201)
            self.assertTrue(client.get(public, headers=embed).json()["ready"])
            with patch.dict(os.environ, {"EMBEDDING_PROVIDER": "openai"}):
                self.assertFalse(client.get(public, headers=embed).json()["ready"])

    def test_admin_permissions_and_database_provider_keys(self):
        with TestClient(app) as client:
            supervisor = self.sign_up(client, "owner@example.com")
            admin = self.sign_up(client, "credential-admin@example.com")
            account_store = app.state.account_store
            account_store.set_role("owner@example.com", "super_admin")
            account_store.set_role("credential-admin@example.com", "admin")
            url = "/admin/credentials/openai"
            secret = "example-provider-key-for-test"
            self.assertEqual(client.put(url, headers=admin, json={"key": secret}).status_code, 204)
            response = client.get("/admin/credentials", headers=admin)
            self.assertNotIn(secret, response.text)
            self.assertEqual(app.state.provider_credentials.get_keys()["openai"], secret)
            with account_store.database.connection() as connection:
                row = connection.execute("SELECT encrypted_key FROM provider_credentials WHERE provider = 'openai'").fetchone()
            self.assertNotIn(secret.encode(), row["encrypted_key"])

            self.assertEqual(client.put("/admin/permissions", headers=admin, json={"permissions": []}).status_code, 403)
            updated = client.put("/admin/permissions", headers=supervisor, json={"permissions": ["stats.read"]})
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(client.get("/admin/access", headers=admin).json()["permissions"], ["stats.read"])
            self.assertEqual(client.get("/admin/settings", headers=admin).status_code, 403)
            self.assertEqual(client.delete(url, headers=admin).status_code, 403)
            self.assertEqual(client.get("/admin/stats", headers=admin).status_code, 200)
            self.assertEqual(client.delete(url, headers=supervisor).status_code, 204)

    def test_email_otp_works_once_and_password_sign_in_still_works(self):
        with patch.dict(os.environ, {"SMTP_HOST": "mail.example.com", "SMTP_FROM": "test@example.com"}), TestClient(app) as client:
            self.sign_up(client, "otp@example.com")
            sent = {}
            with patch("app.accounts.routes.send_login_code", side_effect=lambda email, code: sent.update({email: code})):
                self.assertEqual(client.post("/account/otp/request", json={"email": "otp@example.com"}).status_code, 202)
                self.assertEqual(client.post("/account/otp/request", json={"email": "unknown@example.com"}).status_code, 202)
            self.assertEqual(list(sent), ["otp@example.com"])
            code = sent["otp@example.com"]
            other = "111111" if code != "111111" else "222222"
            self.assertEqual(client.post("/account/otp/verify", json={"email": "otp@example.com", "code": other}).status_code, 401)
            self.assertEqual(client.post("/account/otp/verify", json={"email": "otp@example.com", "code": code}).status_code, 200)
            self.assertEqual(client.get("/account/me").json()["email"], "otp@example.com")
            self.assertEqual(client.post("/account/otp/verify", json={"email": "otp@example.com", "code": code}).status_code, 401)
            self.assertEqual(client.post("/account/login", json={
                "email": "otp@example.com", "password": "a-test-password-long",
            }).status_code, 200)

    def test_knowledge_pdf_requires_ownership_and_is_retrievable_on_its_site(self):
        writer = PdfWriter()
        page = writer.add_blank_page(width=360, height=360)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): DictionaryObject({
                    NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }),
            }),
        })
        content = DecodedStreamObject()
        content.set_data(b"BT /F1 12 Tf 15 300 Td (The published refund code is 4455.) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(content)
        pdf = io.BytesIO()
        writer.write(pdf)
        with TestClient(app) as client:
            info = self.create_site(client, "pdf.example.com")
            public = f"/sites/public/{info['site']['public_key']}"
            origin = {"X-Embed-Origin": info["site"]["origin"]}
            visitor = {**origin, **self.auth(str(uuid4()))}
            other_site = self.create_site(client, "other-pdf.example.com")
            route = f"{info['admin']}/documents"
            files = {"file": ("refund-policy.pdf", pdf.getvalue(), "application/pdf")}
            self.assertEqual(client.post(f"{public}/documents", headers=visitor, files=files).status_code, 404)
            self.assertEqual(client.post(route, headers=visitor, files=files).status_code, 401)
            self.assertEqual(client.post(route, headers=other_site["owner"], files=files).status_code, 404)
            uploaded = client.post(route, headers=info["owner"], files=files)
            self.assertEqual(uploaded.status_code, 201, uploaded.text)
            document = uploaded.json()
            request = {"client_id": str(uuid4()), "message": "What is the refund code?"}
            reply = client.post(f"{public}/messages", headers=visitor, json=request)
            self.assertEqual(reply.status_code, 200, reply.text)
            self.assertIn("4455", reply.json()["reply"])
            self.assertEqual(reply.json()["sources"], [{"title": "refund-policy.pdf · p. 1", "url": None}])
            self.assertEqual(client.get(f"{other_site['admin']}/documents", headers=other_site["owner"]).json()["documents"], [])
            self.assertEqual(client.delete(f"{route}/{document['id']}", headers=other_site["owner"]).status_code, 404)
            conversations = client.get(f"{info['admin']}/conversations", headers=info["owner"]).json()["conversations"]
            self.assertEqual(conversations[0]["question"], request["message"])
            self.assertEqual(client.delete(f"{route}/{document['id']}", headers=info["owner"]).status_code, 204)
            self.assertEqual(client.get(route, headers=info["owner"]).json()["documents"], [])

    def test_legacy_private_thread_stays_private_while_new_chat_is_reviewable(self):
        with TestClient(app) as client:
            info = self.create_site(client, "privacy.example.com")
            site_id = info["internal_id"]
            client.post(f"{info['admin']}/faqs", headers=info["owner"],
                        json={"question": "Refund policy?", "answer": "Within 30 days."})
            token = uuid4()
            digest = hashlib.sha256(token.bytes).hexdigest()
            chats = app.state.chat_store
            _, (old_turn, attempt, _) = chats.start_turn(site_id, digest, str(uuid4()), "Old private question")
            chats.finish_turn(old_turn, attempt, {"reply": "Private", "sources": []})
            conversation = chats.conversation_collection.find_one_and_update(
                {"site_id": site_id, "visitor_digest": digest},
                {"$set": {"private_documents": True}},
            )
            public = f"/sites/public/{info['site']['public_key']}"
            embed = {"X-Embed-Origin": info["site"]["origin"], **self.auth(str(token))}
            self.assertEqual(client.post(f"{public}/visit", headers=embed, json={"path": "/services"}).status_code, 204)
            self.assertEqual(client.get(f"{public}/conversation", headers=embed).json()["turns"], [])
            result = client.post(f"{public}/messages", headers=embed,
                                 json={"client_id": str(uuid4()), "message": "Refund policy?"})
            self.assertEqual(result.status_code, 200, result.text)
            summary = client.get(f"{info['admin']}/conversations", headers=info["owner"]).json()["conversations"]
            visitors = client.get(f"{info['admin']}/visitors", headers=info["owner"]).json()["visitors"]
            self.assertEqual([row["question"] for row in summary], ["Refund policy?"])
            self.assertEqual(visitors[0]["last_page"], "/services")
            self.assertEqual(visitors[0]["visitor_id"], summary[0]["visitor_id"])
            self.assertEqual(visitors[0]["conversation_id"], summary[0]["id"])
            self.assertEqual(client.get(f"{info['admin']}/conversations/{conversation['_id']}",
                                        headers=info["owner"]).status_code, 404)
            self.assertTrue(chats.thread(site_id, visitor_digest=digest)["turns"])

    def test_validate_url_checks_homepage_reachability(self):
        with TestClient(app) as client:
            owner = self.sign_up(client, "validator@example.com")
            route = "/sites/admin/validate"
            self.assertEqual(client.post(route, json={"url": "https://example.com"}).status_code, 401)
            self.assertEqual(client.post(route, headers=owner, json={"url": "http://localhost"}).status_code, 422)
            with patch("app.sites.routes.WebsiteFetcher") as fetcher:
                fetcher.return_value.fetch.return_value = Fetched(200, "https://example.com/", "text/html", "")
                response = client.post(route, headers=owner, json={"url": "https://example.com/services"})
                self.assertEqual(response.json(), {"origin": "https://example.com"})
                fetcher.return_value.fetch.assert_called_once_with("https://example.com/")

    def test_soft_delete_disables_access_and_restores_site_data(self):
        with TestClient(app) as client:
            info = self.create_site(client, "archive.example.com")
            owner, admin, site = info["owner"], info["admin"], info["site"]
            stranger = self.sign_up(client, "stranger@example.com")
            public = f"/sites/public/{site['public_key']}"
            visitor = {**self.auth(str(uuid4())), "X-Embed-Origin": site["origin"]}
            faq = {"question": "Refunds?", "answer": "Within 30 days."}
            self.assertEqual(client.post(f"{admin}/faqs", headers=owner, json=faq).status_code, 201)
            message = {"client_id": str(uuid4()), "message": faq["question"]}
            original = client.post(f"{public}/messages", headers=visitor, json=message)
            self.assertEqual(original.status_code, 200)
            store = app.state.site_store
            job_id = store.start_crawl(info["internal_id"])
            self.assertIsNotNone(job_id)

            self.assertEqual(client.delete(admin, headers=stranger).status_code, 404)
            self.assertEqual(client.delete(admin, headers=owner).status_code, 204)
            archived = client.get("/sites/admin?deleted=true", headers=owner).json()["sites"]
            self.assertEqual([entry["id"] for entry in archived], [site["id"]])
            self.assertEqual(client.delete(admin, headers=owner).status_code, 204)
            self.assertEqual(client.get("/sites/admin?deleted=true", headers=owner).json()["sites"], archived)
            self.assertEqual(client.get("/sites/admin?deleted=true", headers=stranger).json()["sites"], [])
            self.assertEqual(client.get("/sites/admin", headers=owner).json()["sites"], [])
            for route in (admin, f"{admin}/faqs", public, f"{public}/conversation"):
                self.assertEqual(client.get(route, headers={**visitor, **owner}).status_code, 404)
            self.assertEqual(client.post(f"{public}/messages", headers=visitor, json=message).status_code, 404)
            self.assertEqual(store.platform_totals()["websites"], 0)
            self.assertEqual(client.post(f"{admin}/restore", headers=stranger).status_code, 404)

            restored = client.post(f"{admin}/restore", headers=owner)
            self.assertEqual(restored.status_code, 200, restored.text)
            self.assertEqual(restored.json()["public_key"], site["public_key"])
            self.assertEqual(restored.json()["id"], site["id"])
            self.assertEqual(restored.json()["status"], "idle")
            store.fail_crawl(info["internal_id"], job_id, "An obsolete crawl ended.")
            self.assertEqual(client.get(admin, headers=owner).json()["status"], "idle")
            self.assertEqual(client.get(f"{public}/conversation", headers=visitor).json()["turns"], [original.json()])
            self.assertEqual(client.post(f"{public}/messages", headers=visitor, json={
                **message, "client_id": str(uuid4()),
            }).json()["reply"], faq["answer"])

    def test_widget_branding_validates_and_serves_only_the_site_logo(self):
        with TestClient(app) as client:
            info = self.create_site(client, "branded.example.com")
            other = self.create_site(client, "unbranded.example.com")
            owner, site = info["owner"], info["site"]
            widget = f"{info['admin']}/widget"
            public = f"/sites/public/{site['public_key']}"
            embed = {"X-Embed-Origin": site["origin"]}
            image = io.BytesIO()
            Image.new("RGB", (32, 32), "teal").save(image, format="PNG")
            logo = "data:image/png;base64," + b64encode(image.getvalue()).decode("ascii")
            self.assertEqual(client.put(widget, headers=other["owner"], json={"logo": logo}).status_code, 404)
            self.assertEqual(client.put(widget, headers=owner, json={"logo": "data:image/png;base64,AAAA"}).status_code, 422)
            self.assertEqual(client.put(widget, headers=owner, json={"logo": "https://example.com/logo.svg"}).status_code, 422)
            response = client.put(widget, headers=owner, json={"logo": logo, "subtitle": "Moving help"})
            self.assertEqual(response.status_code, 200, response.text)
            saved = response.json()["logo"]
            self.assertTrue(saved.startswith("data:image/png;base64,"))
            self.assertEqual(client.put(widget, headers=owner, json={"title": "Ask us"}).json()["logo"], saved)
            self.assertEqual(client.get(public, headers=embed).json()["widget"]["subtitle"], "Moving help")
            other_site = other["site"]
            self.assertIsNone(client.get(f"/sites/public/{other_site['public_key']}", headers={
                "X-Embed-Origin": other_site["origin"],
            }).json()["widget"]["logo"])
            self.assertIsNone(client.put(widget, headers=owner, json={"logo": None}).json()["logo"])
            self.assertIsNone(client.get(public, headers=embed).json()["widget"]["logo"])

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
            self.assertEqual(client.get("/sites/admin/7", headers=owner).status_code, 422)
            claimed = client.post("/sites/admin/claim", headers=owner, json={"key": old_key})
            self.assertEqual(claimed.json()["public_key"], "site_pilot")
            self.assertEqual(client.post("/sites/admin/claim", headers=owner, json={"key": old_key}).status_code, 404)
            site_ulid = claimed.json()["id"]
            conversation = client.get(f"/sites/admin/{site_ulid}/conversations/3", headers=owner)
            self.assertEqual(conversation.json()["turns"][0]["reply"], "Within 30 days.")
            self.assertGreater(self.create_site(client, "new.example.com", owner)["internal_id"], 7)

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

    def test_greeting_skips_ai_providers_and_preserves_the_turn(self):
        class OfflineAssist(FakeAssist):
            async def embed(self, texts, task):
                raise KnowledgeUnavailable("Test provider failure")

        with TestClient(app) as client:
            info = self.create_site(client, "example.com")
            public = f"/sites/public/{info['site']['public_key']}"
            headers = {"X-Embed-Origin": info["site"]["origin"], **self.auth(str(uuid4()))}
            client.post(
                f"{info['admin']}/faqs", headers=info["owner"],
                json={"question": "Refunds?", "answer": "Refunds are available for 14 days."},
            ).raise_for_status()
            greeting = {"client_id": str(uuid4()), "message": " Hello! "}
            with patch.dict(app.dependency_overrides, {support_assist: OfflineAssist}):
                result = client.post(f"{public}/messages", headers=headers, json=greeting)
                result.raise_for_status()
                self.assertEqual(result.json()["status"], "greeting")
                self.assertEqual(result.json()["sources"], [])
                retry = client.post(f"{public}/messages", headers=headers, json=greeting)
                self.assertEqual(retry.json(), result.json())
                question = {"client_id": str(uuid4()), "message": "Hello, what is the refund policy?"}
                self.assertEqual(client.post(f"{public}/messages", headers=headers, json=question).status_code, 502)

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
            site_id = site["internal_id"]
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
