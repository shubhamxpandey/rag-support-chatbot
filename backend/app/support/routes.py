import hashlib
import os
import secrets
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path as ApiPath, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials
from google.genai.errors import APIError
from httpx import HTTPError
from pydantic import BaseModel, StringConstraints, UUID4, ValidationError

from app.core.security import security
from app.support.knowledge import KnowledgeUnavailable, SupportAssist, article_chunks, matching_sources
from app.support.store import SupportStore


def prevent_caching(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/support", tags=["support"], dependencies=[Depends(prevent_caching)])
Status = Literal["open", "resolved"]
ConversationID = Annotated[int, ApiPath(gt=0, le=2**63 - 1)]
After = Annotated[int, Query(ge=0, le=2**63 - 1)]


class NewMessage(BaseModel):
    client_id: UUID4
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class StatusChange(BaseModel):
    status: Status


def init_support():
    default_path = Path(__file__).resolve().parents[2] / "data" / "support.sqlite3"
    store = SupportStore(Path(os.getenv("SUPPORT_DB_PATH") or default_path))
    store.initialize()
    return store


def support_store(request: Request):
    return request.app.state.support_store


def agent_access(credentials: HTTPAuthorizationCredentials = Depends(security)):
    expected = os.getenv("SUPPORT_AGENT_TOKEN", "")
    if not expected:
        raise HTTPException(503, "Agent access has not been configured.")
    if not secrets.compare_digest(credentials.credentials.encode(), expected.encode()):
        raise HTTPException(401, "Invalid agent access key.")


def visitor_access(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        key = UUID(credentials.credentials)
        if key.version != 4 or str(key) != credentials.credentials:
            raise ValueError
    except ValueError:
        raise HTTPException(401, "Invalid visitor session.") from None
    return hashlib.sha256(key.bytes).hexdigest()


Store = Annotated[SupportStore, Depends(support_store)]
Visitor = Annotated[str, Depends(visitor_access)]


def require_thread(thread):
    if thread is None:
        raise HTTPException(404, "Conversation not found.")
    return thread


def require_message(result):
    status, message = result
    if status == "missing":
        raise HTTPException(404, "Conversation not found.")
    if status == "resolved":
        raise HTTPException(409, "This conversation has been resolved.")
    if status == "conflict":
        raise HTTPException(409, "This message ID has already been used.")
    return message


@router.get("/visitor/conversation")
def visitor_thread(store: Store, visitor_key: Visitor, after: After = 0):
    return require_thread(store.thread(after, visitor_key=visitor_key))


@router.post("/visitor/messages", status_code=201)
def visitor_message(message: NewMessage, store: Store, visitor_key: Visitor):
    return require_message(store.send("visitor", str(message.client_id), message.body, visitor_key=visitor_key))


agent = APIRouter(prefix="/agent", dependencies=[Depends(agent_access)])


@agent.get("/conversations")
def inbox(store: Store, status: Status = "open", offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0):
    return store.inbox(status, offset)


@agent.get("/conversations/{conversation_id}")
def agent_thread(conversation_id: ConversationID, store: Store, after: After = 0):
    return require_thread(store.thread(after, conversation_id=conversation_id))


@agent.post("/conversations/{conversation_id}/messages", status_code=201)
def agent_message(conversation_id: ConversationID, message: NewMessage, store: Store):
    return require_message(store.send("agent", str(message.client_id), message.body, conversation_id=conversation_id))


@agent.patch("/conversations/{conversation_id}")
def change_status(conversation_id: ConversationID, change: StatusChange, store: Store):
    return require_thread(store.set_status(conversation_id, change.status))


class Article(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


def support_assist(request: Request):
    settings = getattr(request.app.state, "model_settings_store", None)
    if settings is not None:
        from app.sites.model_providers import WebsiteAssist

        return WebsiteAssist(settings.get(), request.app.state.provider_credentials.get_keys())
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or key == "your_gemini_api_key":
        raise HTTPException(503, "Set GEMINI_API_KEY to use knowledge indexing and AI drafts.")
    return SupportAssist(key)


Assist = Annotated[SupportAssist, Depends(support_assist)]
ArticleID = Annotated[int, ApiPath(gt=0, le=2**63 - 1)]
AI_ERRORS = (APIError, HTTPError, KnowledgeUnavailable, ValidationError)


@agent.get("/knowledge")
def list_articles(store: Store):
    return {"articles": store.articles()}


async def index_article(store: SupportStore, assist: SupportAssist, article: Article, article_id=None):
    chunks = article_chunks(article.body)
    try:
        vectors = await assist.embed([f"{article.title}\n{chunk}" for chunk in chunks], "RETRIEVAL_DOCUMENT")
    except AI_ERRORS:
        raise HTTPException(502, "Knowledge indexing failed. Check the Gemini configuration or try again.") from None
    status, result = await run_in_threadpool(store.save_article, article_id, article.title, article.body, chunks, vectors)
    if status == "limit":
        raise HTTPException(409, "This knowledge base supports up to 200 articles.")
    if status == "missing":
        raise HTTPException(404, "Article not found.")
    return result


@agent.post("/knowledge", status_code=201)
async def add_article(article: Article, store: Store, assist: Assist):
    return await index_article(store, assist, article)


@agent.put("/knowledge/{article_id}")
async def update_article(article_id: ArticleID, article: Article, store: Store, assist: Assist):
    return await index_article(store, assist, article, article_id)


@agent.delete("/knowledge/{article_id}")
def delete_article(article_id: ArticleID, store: Store):
    if not store.delete_article(article_id):
        raise HTTPException(404, "Article not found.")
    return {"deleted": True}


@agent.post("/conversations/{conversation_id}/draft")
async def draft_reply(conversation_id: ConversationID, store: Store, assist: Assist):
    status, messages = require_thread(await run_in_threadpool(store.draft_context, conversation_id))
    if status == "resolved":
        raise HTTPException(409, "Reopen the conversation before drafting a reply.")
    question = "\n".join(message["body"] for message in messages if message["sender"] == "visitor")
    rows = await run_in_threadpool(store.knowledge_chunks)
    if not question or not rows:
        return {"reply": "", "sources": []}

    try:
        query, = await assist.embed([question[-2400:]], "RETRIEVAL_QUERY")
        sources = await run_in_threadpool(matching_sources, rows, query)
        if not sources:
            return {"reply": "", "sources": []}
        draft = await assist.draft(messages, sources)
    except AI_ERRORS:
        raise HTTPException(502, "Could not draft a reply. Check the Gemini configuration or try again.") from None

    citations = [source for source in sources if source["id"] in draft.source_ids]
    if not citations or not draft.reply.strip() or len(draft.reply) > 4000:
        return {"reply": "", "sources": []}
    return {"reply": draft.reply.strip(), "sources": citations}


router.include_router(agent)
