import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.sites.crawler import CrawlError, Fetched, Page, crawl_site, public_address, sitemap_locations
from app.support.knowledge import Draft
from app.support.routes import support_assist


class FakeAssist:
    async def embed(self, texts, task):
        return [[1.0, 0.0] if "refund" in text.lower() else [0.0, 1.0] for text in texts]

    async def draft(self, messages, sources):
        return Draft(reply=sources[0]["excerpt"], source_ids=[sources[0]["id"]])


class SiteFlowTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, {
            "SUPPORT_DB_PATH": str(Path(directory) / "sites.sqlite3"),
            "SITE_ENROLLMENT_KEY": "test-enrollment",
            "SITE_WIDGET_ORIGIN": "https://chat.example.com",
        }))
        stack.enter_context(patch.dict(app.dependency_overrides, {support_assist: FakeAssist}))

    @staticmethod
    def auth(key):
        return {"Authorization": f"Bearer {key}"}

    def create_site(self, client, host):
        result = client.post("/sites/admin/setup", headers=self.auth("test-enrollment"), json={
            "name": host,
            "url": f"https://{host}/some-page",
        })
        self.assertEqual(result.status_code, 201)
        return result.json()

    def test_site_setup_background_index_and_isolated_public_answers(self):
        def crawl(origin, public_key, widget_url):
            self.assertTrue(public_key.startswith("site_"))
            self.assertEqual(widget_url, "https://chat.example.com/support-widget.js")
            return [Page(origin + "/returns", "Refund policy", f"Refund policy for {origin}.")]

        with patch("app.sites.routes.crawl_site", side_effect=crawl), TestClient(app) as client:
            a = self.create_site(client, "alpha.example.com")
            b = self.create_site(client, "beta.example.com")
            self.assertNotEqual(a["owner_key"], b["owner_key"])
            self.assertNotEqual(a["site"]["public_key"], b["site"]["public_key"])
            first = a["site"]
            embed = {"X-Embed-Origin": first["origin"]}
            public_path = "/sites/public/" + first["public_key"]
            self.assertEqual(client.get(public_path, headers=embed).json()["ready"], False)
            self.assertEqual(client.post(public_path + "/answer", headers=embed, json={"message": "Refund?"}).status_code, 409)
            self.assertEqual(client.get("/sites/admin/site", headers=self.auth(first["public_key"])).status_code, 401)

            for item in (a, b):
                owner = self.auth(item["owner_key"])
                self.assertEqual(client.post("/sites/admin/crawl", headers=owner).status_code, 202)
                dashboard = client.get("/sites/admin/site", headers=owner).json()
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
