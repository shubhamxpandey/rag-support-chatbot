import http.client
import logging
import os
import secrets
import sqlite3
from time import time
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, StringConstraints

from app.core.security import security
from app.sites.crawler import CrawlError, crawl_site, site_origin
from app.sites.store import SiteStore
from app.support.knowledge import article_chunks, matching_sources
from app.support.routes import AI_ERRORS, Assist, prevent_caching

router = APIRouter(prefix="/sites", tags=["website chat"], dependencies=[Depends(prevent_caching)])
logger = logging.getLogger(__name__)


class NewSite(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class Question(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


def site_store(request: Request):
    return request.app.state.site_store


Store = Annotated[SiteStore, Depends(site_store)]
Credential = Annotated[HTTPAuthorizationCredentials, Depends(security)]


def widget_script():
    return (os.getenv("SITE_WIDGET_ORIGIN") or "http://localhost:5173").rstrip("/") + "/support-widget.js"


def site_summary(site):
    status = site["status"]
    error = site["error"]
    if status == "running" and time() - site["started_at"] >= 480:
        status, error = "error", "Indexing was interrupted. Start another crawl."
    return {
        "name": site["name"], "origin": site["origin"], "public_key": site["public_key"],
        "script_url": widget_script(), "status": status, "error": error,
        "page_count": site["page_count"], "indexed_at": site["indexed_at"],
    }


def owner_site(store: Store, credentials: Credential):
    site = store.owner_site(credentials.credentials)
    if site is None:
        raise HTTPException(401, "Invalid dashboard access key.")
    return site


Owner = Annotated[sqlite3.Row, Depends(owner_site)]


@router.post("/admin/setup", status_code=201)
def create_site(body: NewSite, store: Store, credentials: Credential):
    enrollment = os.getenv("SITE_ENROLLMENT_KEY", "")
    if not enrollment:
        raise HTTPException(503, "Set SITE_ENROLLMENT_KEY to open dashboard registration.")
    if not secrets.compare_digest(enrollment.encode(), credentials.credentials.encode()):
        raise HTTPException(401, "Invalid enrollment key.")
    try:
        origin = site_origin(body.url)
    except CrawlError as error:
        raise HTTPException(422, str(error)) from None
    result = store.create(body.name, origin)
    if result is None:
        raise HTTPException(409, "This installation has reached its website limit.")
    site, owner_token = result
    return {"site": site_summary(site), "owner_key": owner_token}


@router.get("/admin/site")
def get_site(site: Owner, store: Store):
    return {**site_summary(site), "pages": store.indexed_pages(site["id"])}


async def index_website(store, site, job_id, assist, script_url):
    site_id = site["id"]
    try:
        pages = await run_in_threadpool(crawl_site, site["origin"], site["public_key"], script_url)
        chunks = [(page, excerpt) for page in pages for excerpt in article_chunks(page.text)]
        indexed = []
        for start in range(0, len(chunks), 20):
            batch = chunks[start:start + 20]
            vectors = await assist.embed([f"{page.title}\n{excerpt}" for page, excerpt in batch], "RETRIEVAL_DOCUMENT")
            indexed.extend((page, excerpt, vector) for (page, excerpt), vector in zip(batch, vectors, strict=True))
        await run_in_threadpool(store.finish_crawl, site_id, job_id, pages, indexed)
    except CrawlError as error:
        await run_in_threadpool(store.fail_crawl, site_id, job_id, str(error))
    except (OSError, http.client.HTTPException):
        await run_in_threadpool(store.fail_crawl, site_id, job_id, "Could not read the website over public HTTPS.")
    except AI_ERRORS:
        await run_in_threadpool(store.fail_crawl, site_id, job_id, "Embedding failed. Check the Gemini configuration and try again.")
    except Exception:
        logger.exception("Website indexing failed for site %s", site_id)
        await run_in_threadpool(store.fail_crawl, site_id, job_id, "Indexing failed. Try again.")


@router.post("/admin/crawl", status_code=202)
def start_crawl(tasks: BackgroundTasks, site: Owner, store: Store, assist: Assist):
    job_id = store.start_crawl(site["id"])
    if not job_id:
        raise HTTPException(409, "A crawl is running or was started recently. Check back shortly.")
    tasks.add_task(index_website, store, site, job_id, assist, widget_script())
    return {"status": "running"}


def installed_site(key: str, store: Store, parent_origin: Annotated[str, Header(alias="X-Embed-Origin")]):
    site = store.public_site(key)
    if site is None or not secrets.compare_digest(site["origin"].encode(), parent_origin.encode()):
        raise HTTPException(404, "Website chatbot is unavailable for this domain.")
    return site


Installed = Annotated[sqlite3.Row, Depends(installed_site)]


@router.get("/public/{key}")
def widget_config(site: Installed):
    return {"name": site["name"], "origin": site["origin"], "ready": bool(site["page_count"])}


@router.post("/public/{key}/answer")
async def answer(body: Question, site: Installed, store: Store, assist: Assist):
    if not site["page_count"]:
        raise HTTPException(409, "Website indexing is still pending.")
    site_id = site["id"]
    if not await run_in_threadpool(store.charge_answer, site_id):
        raise HTTPException(429, "This site has reached its hourly chat limit. Try again later.")
    rows = await run_in_threadpool(store.chunks, site_id)
    fallback = {"reply": "I couldn’t find an answer on this website. Please contact the site’s support team.", "sources": []}
    try:
        query, = await assist.embed([body.message], "RETRIEVAL_QUERY")
        sources = await run_in_threadpool(matching_sources, rows, query)
        if not sources:
            return fallback
        result = await assist.draft([{"sender": "visitor", "body": body.message}], sources)
    except AI_ERRORS:
        raise HTTPException(502, "The chatbot is temporarily unavailable. Please try again.") from None

    links = {source["url"]: {"title": source["title"], "url": source["url"]}
             for source in sources if source["id"] in result.source_ids}
    reply = result.reply.strip()
    return {"reply": reply, "sources": list(links.values())} if links and 0 < len(reply) <= 4000 else fallback
