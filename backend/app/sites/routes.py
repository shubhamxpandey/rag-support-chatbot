import http.client
import logging
import os
import secrets
from pathlib import PurePath
from time import time
from typing import Annotated

from fastapi import Path as ApiPath
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StringConstraints, UUID4, field_validator

from app.accounts.routes import Account
from app.core.ulid import ULID_PATTERN
from app.sites.answers import answer_question, greeting_reply
from app.sites.chat_store import ChatStore
from app.sites.crawler import CrawlError, WebsiteFetcher, crawl_site, site_origin
from app.sites.documents import MAX_FILE_BYTES, DocumentStore, InvalidPdf, extract_pdf
from app.sites.embeddings import GEMINI_EMBEDDING_PROFILE, embedding_settings
from app.sites.store import SiteStore
from app.sites.widget_branding import MAX_LOGO_DATA_LENGTH, normalize_logo
from app.support.knowledge import article_chunks
from app.support.routes import AI_ERRORS, Assist, ConversationID, Visitor, prevent_caching

router = APIRouter(prefix="/sites", tags=["website chat"], dependencies=[Depends(prevent_caching)])
logger = logging.getLogger(__name__)


class WebsiteUrl(BaseModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class NewSite(WebsiteUrl):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class WidgetVisit(BaseModel):
    path: Annotated[str, StringConstraints(max_length=512, pattern=r"^/([^/?#][^?#]*)?$")] | None = None


class LegacySiteClaim(BaseModel):
    key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class Question(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ChatMessage(Question):
    client_id: UUID4


class WidgetSettings(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    subtitle: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = "AI assistant"
    logo: Annotated[str, StringConstraints(max_length=MAX_LOGO_DATA_LENGTH)] | None = None
    greeting: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] = ""
    accent_color: Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")] = "#145a9a"
    suggestions: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]] = Field(
        default_factory=list, max_length=3,
    )


class WidgetUpdate(WidgetSettings):
    @field_validator("logo")
    @classmethod
    def check_logo(cls, logo):
        return normalize_logo(logo) if logo else None


class Faq(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


def chat_store(request: Request):
    return request.app.state.chat_store


Chats = Annotated[ChatStore, Depends(chat_store)]
Before = Annotated[int | None, Query(gt=0, le=2**63 - 1)]


def document_store(request: Request):
    return request.app.state.document_store


Documents = Annotated[DocumentStore, Depends(document_store)]


def site_store(request: Request):
    return request.app.state.site_store


Store = Annotated[SiteStore, Depends(site_store)]
SiteULID = Annotated[str, ApiPath(min_length=26, max_length=26, pattern=ULID_PATTERN)]


def widget_script():
    return (os.getenv("SITE_WIDGET_ORIGIN") or "http://localhost:5173").rstrip("/") + "/support-widget.js"


def site_summary(site):
    status = site["status"]
    error = site["error"]
    if status == "running" and time() - site["started_at"] >= 480:
        status, error = "error", "Indexing was interrupted. Start another crawl."
    return {
        "id": site["ulid"], "name": site["name"], "origin": site["origin"], "public_key": site["public_key"],
        "script_url": widget_script(), "status": status, "error": error,
        "page_count": site["page_count"], "indexed_at": site["indexed_at"],
    }


def owner_site(site_ulid: SiteULID, store: Store, account: Account):
    site = store.owner_site(account["id"], site_ulid)
    if site is None:
        raise HTTPException(404, "Website not found.")
    return site


Owner = Annotated[dict, Depends(owner_site)]


@router.get("/admin")
def list_sites(store: Store, account: Account, deleted: bool = False):
    sites = store.list_sites(account["id"], deleted=deleted)
    if deleted:
        return {"sites": [
            {"id": site["ulid"], "name": site["name"], "origin": site["origin"], "deleted_at": site["deleted_at"]}
            for site in sites
        ]}
    return {"sites": [site_summary(site) for site in sites]}


@router.post("/admin", status_code=201)
def create_site(body: NewSite, store: Store, account: Account):
    try:
        origin = site_origin(body.url)
    except CrawlError as error:
        raise HTTPException(422, str(error)) from None
    site = store.create(account["id"], body.name, origin)
    if site is None:
        raise HTTPException(409, "Your account has reached its website limit.")
    return site_summary(site)


@router.post("/admin/validate")
def validate_website(body: WebsiteUrl, account: Account):
    try:
        origin = site_origin(body.url)
        page = WebsiteFetcher(origin, fetch_limit=5, time_limit=8).fetch(f"{origin}/")
    except CrawlError as error:
        raise HTTPException(422, str(error)) from None
    except (OSError, http.client.HTTPException):
        raise HTTPException(422, "Could not reach the website over public HTTPS.") from None
    if page.status != 200 or page.content_type not in ("text/html", "application/xhtml+xml"):
        raise HTTPException(422, "The homepage did not return a readable HTML page.")
    return {"origin": origin}


@router.post("/admin/claim")
def claim_legacy_site(body: LegacySiteClaim, store: Store, account: Account):
    site = store.claim_legacy_site(account["id"], body.key)
    if not site:
        raise HTTPException(404, "No unclaimed website matches that key.")
    return site_summary(site)


@router.get("/admin/{site_ulid}")
def get_site(site: Owner, store: Store):
    return {
        **site_summary(site), "pages": store.indexed_pages(site["id"]),
        "widget": store.widget_settings(site["id"]),
    }


@router.delete("/admin/{site_ulid}", status_code=204)
def delete_site(site_ulid: SiteULID, store: Store, account: Account):
    if not store.soft_delete(account["id"], site_ulid):
        raise HTTPException(404, "Website not found.")


@router.post("/admin/{site_ulid}/restore")
def restore_site(site_ulid: SiteULID, store: Store, account: Account):
    status, site = store.restore(account["id"], site_ulid)
    if status == "missing":
        raise HTTPException(404, "Website not found.")
    if status == "limited":
        raise HTTPException(409, "Delete an active website before restoring this one. Your limit is 30 active websites.")
    return site_summary(site)


@router.put("/admin/{site_ulid}/widget")
def save_widget(body: WidgetUpdate, site: Owner, store: Store):
    settings = store.save_widget_settings(site["id"], body.model_dump(exclude_unset=True))
    return WidgetSettings.model_validate(settings)


@router.get("/admin/{site_ulid}/faqs")
def list_faqs(site: Owner, store: Store):
    return {"faqs": store.faqs(site["id"])}


async def save_faq(body: Faq, site, store, assist, faq_id=None):
    try:
        vector, = await assist.embed([f"{body.question}\n{body.answer}"], "RETRIEVAL_DOCUMENT")
    except AI_ERRORS:
        raise HTTPException(502, "Could not index this FAQ. Try again.") from None
    profile = getattr(assist, "embedding_profile", GEMINI_EMBEDDING_PROFILE)
    status, faq = await run_in_threadpool(
        store.save_faq, site["id"], faq_id, body.question, body.answer, vector, profile,
    )
    if status == "limited":
        raise HTTPException(409, "This website supports up to 100 FAQs.")
    if status == "missing":
        raise HTTPException(404, "FAQ not found.")
    return faq


@router.post("/admin/{site_ulid}/faqs", status_code=201)
async def create_faq(body: Faq, site: Owner, store: Store, assist: Assist):
    return await save_faq(body, site, store, assist)


@router.put("/admin/{site_ulid}/faqs/{faq_id}")
async def update_faq(faq_id: ConversationID, body: Faq, site: Owner, store: Store, assist: Assist):
    return await save_faq(body, site, store, assist, faq_id)


@router.delete("/admin/{site_ulid}/faqs/{faq_id}")
def delete_faq(faq_id: ConversationID, site: Owner, store: Store):
    if not store.delete_faq(site["id"], faq_id):
        raise HTTPException(404, "FAQ not found.")
    return {"deleted": True}


@router.get("/admin/{site_ulid}/visitors")
def admin_visitors(site: Owner, chats: Chats, offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0):
    return chats.site_visitors(site["id"], offset)


@router.get("/admin/{site_ulid}/conversations")
def admin_conversations(site: Owner, chats: Chats, unanswered: bool = False,
                        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0):
    return chats.conversations(site["id"], unanswered, offset)


@router.get("/admin/{site_ulid}/conversations/{conversation_id}")
def admin_conversation(conversation_id: ConversationID, site: Owner, chats: Chats, before: Before = None):
    thread = chats.thread(site["id"], conversation_id=conversation_id, before=before)
    if thread is None:
        raise HTTPException(404, "Conversation not found.")
    return thread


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
        profile = getattr(assist, "embedding_profile", GEMINI_EMBEDDING_PROFILE)
        await run_in_threadpool(store.finish_crawl, site_id, job_id, pages, indexed, profile)
    except CrawlError as error:
        await run_in_threadpool(store.fail_crawl, site_id, job_id, str(error))
    except (OSError, http.client.HTTPException):
        await run_in_threadpool(store.fail_crawl, site_id, job_id, "Could not read the website over public HTTPS.")
    except AI_ERRORS:
        await run_in_threadpool(store.fail_crawl, site_id, job_id, "Embedding failed. Check the configured embedding provider and try again.")
    except Exception:
        logger.exception("Website indexing failed for site %s", site_id)
        await run_in_threadpool(store.fail_crawl, site_id, job_id, "Indexing failed. Try again.")


@router.post("/admin/{site_ulid}/crawl", status_code=202)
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


Installed = Annotated[dict, Depends(installed_site)]


@router.get("/public/{key}")
def widget_config(site: Installed, store: Store):
    settings = WidgetSettings.model_validate(site["settings"]) if site["settings"] else WidgetSettings()
    ready = store.has_knowledge(site["id"], embedding_settings().profile)
    return {"name": site["name"], "origin": site["origin"], "ready": ready, "widget": settings}


@router.post("/public/{key}/visit", status_code=204)
def widget_visit(site: Installed, visitor: Visitor, chats: Chats, body: WidgetVisit | None = None):
    chats.record_visit(site["id"], visitor, body.path if body else None)


@router.get("/public/{key}/conversation")
def visitor_conversation(site: Installed, visitor: Visitor, chats: Chats, before: Before = None):
    digest = chats.reviewable_digest(site["id"], visitor)
    return chats.thread(site["id"], visitor_digest=digest, before=before) or {"turns": [], "has_more": False}


@router.get("/admin/{site_ulid}/documents")
def site_documents(site: Owner, documents: Documents):
    return {"documents": documents.list(site["id"], embedding_settings().profile)}


@router.post("/admin/{site_ulid}/documents", status_code=201)
async def upload_document(file: UploadFile, site: Owner, documents: Documents, assist: Assist):
    if file.size is not None and file.size > MAX_FILE_BYTES:
        raise HTTPException(413, "Upload a PDF up to 8 MB.")
    payload = await file.read(MAX_FILE_BYTES + 1)
    if len(payload) > MAX_FILE_BYTES:
        raise HTTPException(413, "Upload a PDF up to 8 MB.")
    title = PurePath((file.filename or "Document.pdf").replace("\\", "/")).name[:160] or "Document.pdf"
    profile = getattr(assist, "embedding_profile", GEMINI_EMBEDDING_PROFILE)
    reservation, document_id = await run_in_threadpool(documents.reserve, site["id"], title, profile)
    if reservation == "full":
        raise HTTPException(409, "Remove a PDF before uploading another. This website supports 20 PDFs.")
    if reservation == "limited":
        raise HTTPException(429, "This website has reached its hourly PDF upload limit.")
    saved = None
    try:
        passages = await run_in_threadpool(extract_pdf, payload)
        chunks = []
        for start in range(0, len(passages), 20):
            batch = passages[start:start + 20]
            vectors = await assist.embed([excerpt for _, excerpt in batch], "RETRIEVAL_DOCUMENT")
            chunks.extend((page, excerpt, vector) for (page, excerpt), vector in zip(batch, vectors, strict=True))
        saved = await run_in_threadpool(documents.finish, document_id, chunks)
        if saved is None:
            raise HTTPException(409, "The PDF upload expired. Try again.")
        return {**saved, "ready": True}
    except InvalidPdf as error:
        raise HTTPException(422, str(error)) from None
    except AI_ERRORS:
        raise HTTPException(502, "Could not index this PDF. Check the embedding provider and try again.") from None
    finally:
        if saved is None:
            await run_in_threadpool(documents.remove, site["id"], document_id)


@router.delete("/admin/{site_ulid}/documents/{document_id}", status_code=204)
def remove_document(document_id: ConversationID, site: Owner, documents: Documents):
    if not documents.remove(site["id"], document_id):
        raise HTTPException(404, "PDF not found.")


@router.post("/public/{key}/messages")
async def visitor_message(body: ChatMessage, site: Installed, visitor: Visitor, store: Store, chats: Chats, assist: Assist):
    profile = getattr(assist, "embedding_profile", GEMINI_EMBEDDING_PROFILE)
    if not await run_in_threadpool(store.has_knowledge, site["id"], profile):
        raise HTTPException(409, "The website knowledge is still being set up.")
    digest = await run_in_threadpool(chats.reviewable_digest, site["id"], visitor)
    await run_in_threadpool(chats.record_visit, site["id"], visitor, reviewable=digest)
    status, payload = await run_in_threadpool(chats.start_turn, site["id"], digest, str(body.client_id), body.message)
    if status == "complete":
        return payload
    if status != "started":
        errors = {
            "pending": "This conversation is still waiting for an answer.",
            "conflict": "This message ID has already been used.",
            "superseded": "A newer question has already been sent.",
        }
        raise HTTPException(409, errors[status])
    turn_id, attempt, history = payload
    greeting = greeting_reply(body.message)
    if greeting is not None:
        saved = await run_in_threadpool(chats.finish_turn, turn_id, attempt, greeting, outcome="greeting")
    else:
        if not await run_in_threadpool(store.charge_answer, site["id"]):
            await run_in_threadpool(chats.fail_turn, turn_id, attempt)
            raise HTTPException(429, "This site has reached its hourly chat limit. Try again later.")
        try:
            response = await answer_question(store, assist, site["id"], body.message, history)
        except AI_ERRORS:
            await run_in_threadpool(chats.fail_turn, turn_id, attempt)
            raise HTTPException(502, "The chatbot is temporarily unavailable. Try again.") from None
        model = getattr(assist, "last_model", None)
        if model:
            response["generation_model"] = model
        saved = await run_in_threadpool(chats.finish_turn, turn_id, attempt, response)
    if saved is None:
        raise HTTPException(409, "A newer attempt is processing this question.")
    return saved


async def single_answer(body, site_id, store, assist):
    greeting = greeting_reply(body.message)
    if greeting is not None:
        return greeting
    if not await run_in_threadpool(store.charge_answer, site_id):
        raise HTTPException(429, "This site has reached its hourly chat limit. Try again later.")
    try:
        return await answer_question(store, assist, site_id, body.message)
    except AI_ERRORS:
        raise HTTPException(502, "The chatbot is temporarily unavailable. Try again.") from None


@router.post("/admin/{site_ulid}/preview")
async def preview(body: Question, site: Owner, store: Store, assist: Assist):
    return await single_answer(body, site["id"], store, assist)


@router.post("/public/{key}/answer")
async def answer(body: Question, site: Installed, store: Store, assist: Assist):
    profile = getattr(assist, "embedding_profile", GEMINI_EMBEDDING_PROFILE)
    if not await run_in_threadpool(store.has_knowledge, site["id"], profile):
        raise HTTPException(409, "Website indexing is still pending.")
    return await single_answer(body, site["id"], store, assist)
