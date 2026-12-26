from fastapi.concurrency import run_in_threadpool

from app.sites.embeddings import GEMINI_EMBEDDING_PROFILE
from app.sites.model_providers import ModelRefusal

GREETINGS = {"hi", "hello", "hey", "namaste", "namaskar", "good morning", "good afternoon", "good evening"}


def greeting_reply(question):
    greeting = question.strip().rstrip(".!?").strip().casefold()
    if greeting in GREETINGS:
        return {"reply": "Hello! How can I help you with this website?", "sources": []}
    return None


def unanswered():
    return {"reply": "I couldn’t find an answer in this website’s knowledge base.", "sources": []}


async def answer_question(store, assist, site_id, question, history=()):
    profile = getattr(assist, "embedding_profile", GEMINI_EMBEDDING_PROFILE)
    if not await run_in_threadpool(store.has_knowledge, site_id, profile):
        return unanswered()
    try:
        search_query = await assist.rewrite_question(question, history) if history else question
    except ModelRefusal:
        return unanswered()
    query, = await assist.embed([search_query], "RETRIEVAL_QUERY")
    sources = await run_in_threadpool(store.relevant_chunks, site_id, profile, query)
    if not sources:
        return unanswered()

    try:
        result = await assist.answer(search_query, sources)
    except ModelRefusal:
        return unanswered()
    citations = {}
    for source in sources:
        if source["id"] in result.source_ids:
            url = source["url"]
            citations[url or source["id"]] = {"title": source["title"], "url": url}
    reply = result.reply.strip()
    if not citations or not 0 < len(reply) <= 4000:
        return unanswered()
    return {"reply": reply, "sources": list(citations.values())}
