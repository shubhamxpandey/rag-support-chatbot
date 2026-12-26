# Website Assistant API

FastAPI serves the standalone website chatbot. See the [project setup](../README.md) for installation and configuration.

## Accounts

- `POST /account/signup` creates an account and opens a dashboard session.
- `POST /account/login` opens a session with email and password.
- `GET /account/me` reads the current session.
- `POST /account/logout` invalidates the session.

PostgreSQL stores accounts, password hashes, sessions, website ownership, and knowledge. The browser receives an HttpOnly session cookie. Serve the dashboard and API on the same origin.

## Dashboard

- `GET /sites/admin` lists websites owned by the signed-in account.
- `POST /sites/admin` registers a website for that account.
- `POST /sites/admin/claim` attaches an imported SQLite website to the account. Its previous dashboard key can be used once.
- `GET /sites/admin/{site_id}` returns the widget snippet, settings, and indexed pages.
- `POST /sites/admin/{site_id}/crawl` verifies the widget and starts indexing.
- `PUT /sites/admin/{site_id}/widget` saves branding and suggested questions.
- `GET/POST /sites/admin/{site_id}/faqs` lists or adds FAQs. Use `PUT/DELETE /sites/admin/{site_id}/faqs/{faq_id}` to update or remove an FAQ.
- `POST /sites/admin/{site_id}/preview` runs a test question using the site's knowledge.
- `GET /sites/admin/{site_id}/conversations` and `GET /sites/admin/{site_id}/conversations/{conversation_id}` review AI chats.

## Widget

- `GET /sites/public/{key}` returns configuration for the registered website origin.
- `GET /sites/public/{key}/conversation` restores the current visitor's saved turns.
- `POST /sites/public/{key}/messages` saves the question and returns a cited reply or a fallback.

Widget conversations use a visitor bearer token separately from dashboard authentication. MongoDB stores the transcript and reply state. Use a replica set so turn reservation and completion can update the transcript and conversation summary atomically. Gemini credentials stay on the backend.
