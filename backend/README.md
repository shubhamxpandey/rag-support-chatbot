# ARIA API

FastAPI serves the standalone website chatbot. See the [project setup](../README.md) for installation and configuration.

## Accounts

- `POST /account/signup` creates an account and opens a dashboard session.
- `POST /account/login` opens a session with email and password.
- `GET /account/me` reads the current session.
- `POST /account/logout` invalidates the session.

PostgreSQL stores accounts, password hashes, sessions, website ownership, and knowledge. The browser receives an HttpOnly session cookie. Serve the dashboard and API on the same origin.

## Dashboard

Website IDs returned by the dashboard API are 26-character ULIDs. Use this value in `{site_ulid}` paths.

- `GET /sites/admin` lists websites owned by the signed-in account.
- `POST /sites/admin` registers a website for that account.
- `POST /sites/admin/validate` checks that the supplied URL has a reachable public HTTPS homepage.
- `POST /sites/admin/claim` attaches an imported SQLite website to the account. Its previous dashboard key can be used once.
- `GET /sites/admin/{site_ulid}` returns the widget snippet, settings, and indexed pages.
- `POST /sites/admin/{site_ulid}/crawl` verifies the widget and starts indexing.
- `PUT /sites/admin/{site_ulid}/widget` saves branding and suggested questions.
- `GET/POST /sites/admin/{site_ulid}/faqs` lists or adds FAQs. Use `PUT/DELETE /sites/admin/{site_ulid}/faqs/{faq_id}` to update or remove an FAQ.
- `POST /sites/admin/{site_ulid}/preview` runs a test question using the site's knowledge.
- `GET /sites/admin/{site_ulid}/visitors` lists recent anonymous sessions and links to their chats.
- `GET /sites/admin/{site_ulid}/conversations` and `GET /sites/admin/{site_ulid}/conversations/{conversation_id}` review AI chats.

## Widget

- `GET /sites/public/{key}` returns configuration for the registered website origin.
- `POST /sites/public/{key}/visit` records a widget visit and optionally its page path.
- `GET /sites/public/{key}/conversation` restores the current visitor's saved turns.
- `POST /sites/public/{key}/messages` saves the question and returns a cited reply or a fallback.

Widget conversations use a visitor bearer token separately from dashboard authentication. MongoDB stores the transcript and reply state. Use a replica set so turn reservation and completion can update the transcript and conversation summary atomically. Gemini credentials stay on the backend.

## Platform administration

- `GET /admin/stats?days=30` returns platform totals and daily widget visitors in UTC.
- `GET /admin/settings` returns generation model choices and provider configuration status.
- `PUT /admin/settings` changes the primary and fallback answer model.

These routes require an `admin` or `super_admin` role. Transcript access remains limited to website owners.

- `GET /admin/accounts` lists account emails and roles for Super Admins.
- `PATCH /admin/accounts/{account_id}/role` lets Super Admins assign `user` or `admin`. Existing Super Admin roles can be changed from a trusted terminal.

Use `venv/bin/python -m scripts.set_account_role <account-email> super_admin` to grant Super Admin access. Use `--new-account-password-file <private-path>` to provision an account if one has not been created.


## Protected configuration and knowledge PDFs

- `POST /account/otp/request` queues a one-time login code by SMTP for an existing account.
- `POST /account/otp/verify` exchanges an unused valid code for the normal dashboard session.
- `GET /admin/access` returns the signed-in administrator's effective permissions.
- `GET/PUT /admin/permissions` lets a Super Admin view and update the Admin role's permissions.
- `GET /admin/credentials` shows provider key status. Use `PUT/DELETE /admin/credentials/{provider}` to manage encrypted credentials.
- `GET/POST /sites/admin/{site_ulid}/documents` lists or indexes the website’s PDFs for its owner. Uploads use multipart form data with the field `file`.
- `DELETE /sites/admin/{site_ulid}/documents/{document_id}` removes a website PDF and its indexed passages.

PDF retrieval uses pgvector cosine distance over passages with the active embedding profile. The query scopes pages, FAQs, and owner PDFs by website before ranking. Legacy visitor PDFs and their private conversations are preserved separately. Existing website and FAQ embeddings are migrated from JSON to the pgvector type at startup.
