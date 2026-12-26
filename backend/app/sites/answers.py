from fastapi.concurrency import run_in_threadpool

from app.support.knowledge import matching_sources


def unanswered():
    return {"reply": "I couldn’t find an answer in this website’s knowledge base.", "sources": []}


async def answer_question(store, assist, site_id, question, history=()):
    rows = await run_in_threadpool(store.chunks, site_id)
    if not rows:
        return unanswered()
    search_query = await assist.rewrite_question(question, history) if history else question
    query, = await assist.embed([search_query], "RETRIEVAL_QUERY")
    sources = await run_in_threadpool(matching_sources, rows, query)
    if not sources:
        return unanswered()

    result = await assist.answer(search_query, sources)
    citations = {}
    for source in sources:
        if source["id"] in result.source_ids:
            url = source["url"]
            citations[url or source["id"]] = {"title": source["title"], "url": url}
    reply = result.reply.strip()
    if not citations or not 0 < len(reply) <= 4000:
        return unanswered()
    return {"reply": reply, "sources": list(citations.values())}
