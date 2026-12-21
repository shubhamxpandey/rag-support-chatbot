# Chatbot Backend

FastAPI serves the website support widget and the internal CRM assistant. See the [project setup](../README.md) for installation and local configuration.

## Website chatbot

- `POST /sites/admin/setup` creates a website and returns its public widget key and private dashboard key. It requires `SITE_ENROLLMENT_KEY`.
- `GET /sites/admin/site` reads the website configuration, index status, and indexed pages with the dashboard key.
- `POST /sites/admin/crawl` starts a verified website crawl with the dashboard key.
- `GET /sites/public/{key}` loads widget configuration for the registered origin.
- `POST /sites/public/{key}/answer` retrieves passages for that site and returns a reply with source links.

The embed sends the parent origin for site matching. Since the widget key is public, origin matching is a browser embedding check. Public answer requests are rate-limited at the website level. The crawler verifies the installation in the homepage HTML and stores its text embeddings by site.

## Live support

- `GET /support/visitor/conversation` reads the visitor's conversation.
- `POST /support/visitor/messages` starts a conversation or adds a message.
- `GET /support/agent/conversations` lists the open or resolved queue.
- `GET /support/agent/conversations/{id}` reads a transcript.
- `POST /support/agent/conversations/{id}/messages` sends an agent reply.
- `PATCH /support/agent/conversations/{id}` resolves or reopens a conversation.

Visitor requests use their browser's session key as a bearer credential. Agent requests use `SUPPORT_AGENT_TOKEN`. Chat data is stored in the SQLite database at `SUPPORT_DB_PATH`, which defaults to `backend/data/support.sqlite3`.

## Knowledge and AI drafts

- `GET /support/agent/knowledge` lists support articles.
- `POST /support/agent/knowledge` creates and indexes an article.
- `PUT /support/agent/knowledge/{id}` updates an article and replaces its embeddings.
- `DELETE /support/agent/knowledge/{id}` removes an article and its embeddings.
- `POST /support/agent/conversations/{id}/draft` returns a suggested reply and its supporting excerpts.

The draft endpoint does not create a chat message. Indexing and drafting require `GEMINI_API_KEY`. Set `SUPPORT_REPLY_MODEL` to override the generation model.

## CRM assistant

- `GET /health` checks whether the FastAPI service is running.
- `POST /test-ai` handles CRM assistant requests.
- `GET /test-todos` searches CRM to-dos.

CRM requests present a CRM bearer token. The CRM client forwards it to the CRM backend for record lookups.
