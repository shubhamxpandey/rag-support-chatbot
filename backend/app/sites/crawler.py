import http.client
import ipaddress
import re
import socket
import ssl
from collections import deque
from dataclasses import dataclass
from html.parser import HTMLParser
from time import monotonic, sleep
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

USER_AGENT = "WebsiteSupportBot"
MAX_PAGES = 30
MAX_BYTES = 1_000_000
TLS = ssl.create_default_context()
HOSTNAME = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$")
SPACE = re.compile(r"\s+")


class CrawlError(Exception):
    pass


def site_origin(raw: str) -> str:
    try:
        url = urlsplit(raw)
        host = (url.hostname or "").encode("idna").decode().lower().rstrip(".")
        valid = url.scheme == "https" and url.port in (None, 443) and not url.username and not url.password
    except (UnicodeError, ValueError):
        raise CrawlError("Enter a public HTTPS website URL.") from None
    if not valid or not HOSTNAME.fullmatch(host):
        raise CrawlError("Enter a public HTTPS website URL.")
    return f"https://{host}"


def scoped_url(reference: str, source: str, origin: str) -> str | None:
    try:
        url = urlsplit(urljoin(source, reference))
        if site_origin(url.geturl()) != origin or len(url.path) > 1500:
            return None
    except (CrawlError, ValueError):
        return None
    path = quote(url.path or "/", safe="/%:@!$&'()*+,;=-._~")
    return urlunsplit(("https", urlsplit(origin).netloc, path, "", ""))


def public_address(host: str) -> str:
    entries = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(entry[4][0]) for entry in entries]
    if not addresses or any(
        not address.is_global or address.is_multicast or address.is_reserved
        or address.is_loopback or address.is_link_local or address.is_unspecified
        for address in addresses
    ):
        raise CrawlError("The website must resolve to a public network address.")
    return str(next((address for address in addresses if address.version == 4), addresses[0]))


@dataclass
class Fetched:
    status: int
    url: str
    content_type: str
    text: str
    robots: str = ""


class WebsiteFetcher:
    def __init__(self, origin: str, fetch_limit=80, time_limit=90):
        self.origin = origin
        self.host = urlsplit(origin).hostname
        self.address = public_address(self.host)
        self.remaining = fetch_limit
        self.deadline = monotonic() + time_limit

    def fetch(self, url: str, allowed=None) -> Fetched:
        for _ in range(5):
            url = scoped_url(url, self.origin, self.origin)
            if not url or (allowed and not allowed(url)):
                raise CrawlError("The destination is outside the website or disallowed by robots.txt.")
            if self.remaining <= 0 or monotonic() >= self.deadline:
                raise CrawlError("The crawl reached its resource limit.")
            self.remaining -= 1
            timeout = max(0.1, min(5, self.deadline - monotonic()))
            connection = http.client.HTTPConnection(self.host, timeout=timeout)
            try:
                # Connect to the validated IP and verify TLS using the original hostname.
                with socket.create_connection((self.address, 443), timeout=timeout) as transport:
                    with TLS.wrap_socket(transport, server_hostname=self.host) as tls:
                        connection.sock = tls
                        connection.request("GET", urlsplit(url).path, headers={
                            "User-Agent": USER_AGENT,
                            "Accept-Encoding": "identity",
                            "Connection": "close",
                        })
                        with connection.getresponse() as response:
                            if response.status in (301, 302, 303, 307, 308):
                                url = urljoin(url, response.getheader("Location", ""))
                                continue
                            if response.status != 200:
                                return Fetched(response.status, url, "", "")
                            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                                raise CrawlError("The website returned an unsupported encoding.")
                            body = bytearray()
                            while chunk := response.read1(16384):
                                body.extend(chunk)
                                if len(body) > MAX_BYTES or monotonic() >= self.deadline:
                                    raise CrawlError("A website response exceeded the crawl limit.")
                            return Fetched(
                                response.status, url, response.headers.get_content_type(),
                                body.decode("utf-8", errors="replace"), response.getheader("X-Robots-Tag", ""),
                            )
            finally:
                connection.close()
        raise CrawlError("The website redirected too many times.")


class PageParser(HTMLParser):
    ignored = {"script", "style", "noscript", "template", "svg", "nav", "footer", "aside", "header"}
    blocks = {"p", "div", "li", "article", "section", "main", "br", "tr", "td", "h1", "h2", "h3", "h4"}

    def __init__(self, widget_url: str, site_key: str):
        super().__init__(convert_charrefs=True)
        self.widget_url = widget_url
        self.site_key = site_key
        self.links = []
        self.text = []
        self.title = []
        self.hidden = []
        self.in_title = False
        self.verified = False
        self.noindex = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src") == self.widget_url and attrs.get("data-site-key") == self.site_key:
            self.verified = True
        if tag == "a" and attrs.get("href") and len(self.links) < 1000:
            self.links.append(attrs["href"])
        if tag == "meta" and (attrs.get("name") or "").lower() in ("robots", USER_AGENT.lower()):
            self.noindex |= bool(re.search(r"\b(?:noindex|none)\b", attrs.get("content") or "", re.I))
        if tag == "title":
            self.in_title = True
        if tag in self.ignored:
            self.hidden.append(tag)
        if not self.hidden and tag in self.blocks:
            self.text.append(" ")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
        if not self.hidden and tag in self.blocks:
            self.text.append(" ")

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        elif not self.hidden:
            self.text.append(data)


@dataclass
class Page:
    url: str
    title: str
    text: str


def sitemap_locations(text: str) -> tuple[bool, list[str]]:
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        return False, []
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return False, []
    tag = root.tag.rsplit("}", 1)[-1]
    if tag not in ("sitemapindex", "urlset"):
        return False, []
    entries = root.findall("./{*}sitemap/{*}loc" if tag == "sitemapindex" else "./{*}url/{*}loc")
    return tag == "sitemapindex", [item.text.strip() for item in entries[:150] if item.text]


def crawl_site(origin: str, site_key: str, widget_url: str) -> list[Page]:
    fetcher = WebsiteFetcher(origin)
    robots_url = origin + "/robots.txt"
    robots_response = fetcher.fetch(robots_url)
    if robots_response.status not in (200, 404, 410):
        raise CrawlError("Could not read robots.txt. Check that the crawler is allowed to access your site.")
    robots = RobotFileParser(robots_url)
    robots.parse(robots_response.text.splitlines())

    def allowed(url):
        return robots.can_fetch(USER_AGENT, url)

    start = origin + "/"
    if not allowed(start):
        raise CrawlError("robots.txt blocks the homepage for WebsiteSupportBot.")

    crawl_delay = robots.crawl_delay(USER_AGENT) or 0
    rate = robots.request_rate(USER_AGENT)
    delay = max(0.2, crawl_delay, rate.seconds / rate.requests if rate and rate.requests else 0)
    last_request = 0.0

    def fetch_page(url):
        nonlocal last_request
        wait = max(0, last_request + delay - monotonic())
        if monotonic() + wait >= fetcher.deadline:
            raise CrawlError("The crawl reached its time limit.")
        sleep(wait)
        last_request = monotonic()
        return fetcher.fetch(url, allowed)

    home = fetch_page(start)
    parser = PageParser(widget_url, site_key)
    if home.status == 200 and home.content_type in ("text/html", "application/xhtml+xml"):
        parser.feed(home.text)
    if not parser.verified:
        raise CrawlError("Install the generated script on the homepage before indexing.")

    sitemap_queue = deque(robots.site_maps() or [origin + "/sitemap.xml"])
    seen_sitemaps = set()
    discovered = deque([home.url])
    while sitemap_queue and len(seen_sitemaps) < 6:
        url = scoped_url(sitemap_queue.popleft(), origin, origin)
        if not url or url in seen_sitemaps or not allowed(url):
            continue
        seen_sitemaps.add(url)
        try:
            result = fetch_page(url)
        except (OSError, http.client.HTTPException, CrawlError):
            continue
        if result.status != 200:
            continue
        is_index, locations = sitemap_locations(result.text)
        (sitemap_queue if is_index else discovered).extend(locations)

    link_queue = deque()
    seen = set()
    pages = []
    while (discovered or link_queue) and len(seen) < 60 and len(pages) < MAX_PAGES and monotonic() < fetcher.deadline:
        url = scoped_url((discovered or link_queue).popleft(), origin, origin)
        if not url or url in seen or not allowed(url):
            continue
        seen.add(url)
        try:
            page = home if url == home.url else fetch_page(url)
        except (OSError, http.client.HTTPException, CrawlError):
            continue
        if page.status != 200 or page.content_type not in ("text/html", "application/xhtml+xml"):
            continue
        if page.url != url and page.url in seen:
            continue
        seen.add(page.url)
        parsed = parser if page.url == home.url else PageParser(widget_url, site_key)
        if parsed is not parser:
            parsed.feed(page.text)
        link_queue.extend(filter(None, (scoped_url(link, page.url, origin) for link in parsed.links)))
        text = SPACE.sub(" ", "".join(parsed.text)).strip()
        if text and not parsed.noindex and not re.search(r"\b(?:noindex|none)\b", page.robots, re.I):
            title = SPACE.sub(" ", "".join(parsed.title)).strip()[:150] or urlsplit(page.url).path
            pages.append(Page(page.url, title, text[:6500]))
    if not pages:
        raise CrawlError("The website has no indexable text pages the crawler could reach.")
    return pages
