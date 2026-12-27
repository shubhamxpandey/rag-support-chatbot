# ARIA

A standalone AI chatbot for websites. It answers visitor questions using the site’s indexed pages, FAQs, and owner-uploaded PDFs.

## Set up the dashboard

Requires Node.js 22.12+, Python 3.10+, PostgreSQL with pgvector, and a MongoDB replica set. The local Compose stack starts both databases.

```bash
cp -n backend/.env.example backend/.env
npm ci
npm run install:all
docker compose up -d --wait
```

In `backend/.env`, set:

| Setting | Used for |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection for accounts, sites, settings, and knowledge. |
| `MONGODB_URI` | MongoDB replica set connection for visitor conversations and turns. |
| `MONGODB_DATABASE` | MongoDB database name, defaults to `website_assistant`. |
| `GEMINI_API_KEY` | Server-side embedding and answer generation. |
| `SITE_WIDGET_ORIGIN` | Origin serving the frontend and embed script. Locally it defaults to `http://localhost:5173`. |
| `ACCOUNT_COOKIE_SECURE` | Set to `true` for HTTPS deployments. The local example uses `false` for HTTP. |

Run `npm run dev` and open [the dashboard](http://localhost:5173/).

1. Create an account using your email and a password of at least 12 characters. Open **Your websites → Add website** and enter its name and exact public HTTPS origin. **Validate URL** checks homepage reachability over HTTPS.
2. Copy the embed snippet and paste it before the closing body tag on the website homepage. Put it in the shared layout to display the widget on other pages. The snippet contains the public website key.
3. In **Knowledge**, select **Verify and index website**. The backend checks the homepage for the snippet, reads `robots.txt`, discovers pages from sitemaps and internal links, and indexes their readable text. The dashboard reports the indexed pages. Use **Re-index website** after changing the source content.
4. Open the customer website and ask a question covered by one of those pages. The widget shows the reply with links to the source pages. Try asking about something missing from the website next.

## Configure and test the AI widget

Use the **Active website** selector in the workspace sidebar to switch between owned websites. The workspace remembers your last site in this browser and includes the selected site and tab in the dashboard URL. **Your websites** opens the website directory.

- **Install** contains the embed snippet. Paste it in the website's shared layout.
- **Knowledge** has the crawl controls, indexed page list, site-specific FAQs, and Knowledge PDFs. FAQs or indexed PDFs can make the widget ready even before a website crawl. A failed recrawl keeps the previous index available.
- **Widget settings** has the website logo, title, subtitle, greeting, accent color, suggested questions, and an interactive preview. Preview questions use the site's knowledge and AI allowance. They are excluded from visitor conversation history.
- **Conversations** shows saved visitor questions, AI replies, and citations. Use the unanswered filter to find gaps in the site's knowledge.
- **Visitors** shows browser-session IDs, first and last seen times, the latest page path, and a link to each saved conversation.

The installed widget presents one AI conversation. Follow-up questions use recent answered turns, replies display their matched sources, and refreshing restores the transcript if the browser allows embedded storage. MongoDB stores visitor session digests and chat turns, including their source references. AI requests require a configured `GEMINI_API_KEY`.

For a shared demo that works for other visitors, host the frontend at a public HTTPS address. The customer site must serve the snippet in the homepage HTML for the crawler to verify it. A localhost snippet is for testing in your own browser.

## Website deletion and storage

Use the trash icon on a website card to soft-delete it. The website disappears from the active selector and public widget endpoints stop serving it. **Your websites → Deleted websites** lists sites available to restore. Restoration reuses the original embed key. The active website limit applies to restored sites.

| Database | Data |
| --- | --- |
| PostgreSQL | `accounts` stores email, password hashes, and account roles. `account_sessions`, `email_login_codes`, and `auth_limits` support sign-in. `provider_credentials` holds encrypted AI keys. `ai_model_settings` and the admin permission tables hold model choices and access rules. |
| PostgreSQL | `indexed_sites` holds ownership, domain, widget key, crawl state, and the soft-delete timestamp. `site_widget_settings` holds each website’s widget configuration and normalized logo. |
| PostgreSQL with pgvector | `site_chunks`, `site_faqs`, and `site_document_chunks` hold searchable text and embeddings. `site_documents` holds PDF metadata. The original PDF is discarded after extraction. |
| MongoDB | `conversations` and `turns` hold conversation summaries, questions, replies, sources, and reply status. `site_visitors` holds anonymous browser-session visits. `widget_visits` supplies daily visitor totals and `counters` allocates numeric IDs. |

In pgAdmin’s Query Tool for `website_assistant`, this read-only query shows both active and soft-deleted websites.

```sql
SELECT id, ulid, name, origin, page_count, deleted_at
FROM indexed_sites
ORDER BY id;
```

Dashboard URLs use the `ulid` column. Look up that value in PostgreSQL to find the internal numeric `id` used by MongoDB.

In MongoDB Compass, open `website_assistant.conversations` and filter by the PostgreSQL website ID, for example `{ "site_id": 6 }`. To inspect saved messages, open `turns` and filter by the conversation’s numeric `_id` in the `conversation_id` field.

## Follow one question through the system

| Step | What to inspect | Where it runs |
| --- | --- | --- |
| Discover and extract | Compare **Indexed pages** in the dashboard with the sitemap and the text rendered in the source HTML. The crawler reads server-rendered text. | `backend/app/sites/crawler.py` |
| Chunk and embed | Each page becomes short passages. Gemini converts passages into vectors, and PostgreSQL stores the vectors with their site ID and page URL. | `backend/app/sites/routes.py`, `backend/app/sites/store.py` |
| Retrieve | The question becomes a vector. pgvector cosine similarity ranks passages from that site’s pages, FAQs, and owner-uploaded PDFs, and the system selects up to five relevant passages. | `backend/app/support/knowledge.py` |
| Answer and verify | Gemini receives the question and selected passages. The server requires a source citation to return the generated reply and saves the result in the visitor transcript. When evidence is missing, the widget gives a fallback. | `backend/app/sites/routes.py`, `frontend/src/sites/SiteWidget.jsx` |

To evaluate your first site, use a table of questions, expected answers, and expected source URLs. Include FAQs, paraphrases, and questions whose answer is absent. Check the retrieved source first. If retrieval finds the right source and the answer is still wrong, investigate the prompt and generation separately.

## Deploy the pilot

Run `npm run build` and serve `frontend/dist` over HTTPS. Serve `index.html` for `/`, `/admin`, and `/site-widget`, with a fallback to `index.html` for old bookmarked paths. Proxy `/chatbot-api/*` to FastAPI on the same public origin, stripping the prefix, and include that origin in `CORS_ORIGINS`. Set `SITE_WIDGET_ORIGIN` to the same public frontend origin used by the snippet. Use persistent PostgreSQL and MongoDB deployments with authenticated connections. Restrict crawler egress to public networks.

It indexes up to 30 reachable pages per crawl on the exact registered HTTPS origin. It excludes pages blocked by robots rules and pages marked noindex. The website crawler indexes public HTML pages. Website owners can add text-based PDFs from Knowledge. JavaScript-only content, signed-in pages, other subdomains, and scheduled recrawls are outside the crawl flow. Each site has an allowance of 60 public answer requests per hour. The crawler and embeddings run in-process, and an interrupted job can be retried from the dashboard.

## Import an existing SQLite pilot

Stop the old app before taking the SQLite snapshot. Set the destination URLs in `backend/.env`. The destination PostgreSQL website tables and MongoDB chat database must be empty.

```bash
cd backend
venv/bin/python -m scripts.migrate_sqlite /path/to/support.sqlite3
```

The importer keeps widget IDs, site settings, FAQs, indexed pages, and AI chat history. The source is read-only. For a legacy import, the authenticated `POST /sites/admin/claim` endpoint accepts the previous dashboard key as `{"key":"…"}` and attaches the imported site to the signed-in account. New websites use account ownership immediately.

## Tests

Run the tests from `backend/` with `venv/bin/python -m unittest discover -s tests -v`. Supply `TEST_DATABASE_URL` and `TEST_MONGODB_URI` to enable account, migration, and chat integration tests. Each integration test uses a temporary PostgreSQL schema and MongoDB database. The PostgreSQL test role needs permission to create schemas.

## Admin dashboard and AI providers

Signed-in users manage only their own websites and conversations. Platform Admins and Super Admins can open `/admin` to view aggregate counts and daily widget visits, and select the primary and fallback answer models. Only Super Admins can list accounts and grant or revoke the Admin role in **Access control**. The app counts one anonymous browser session per website per UTC day when its installed widget loads. The visitor graph starts collecting after this version is deployed.

Grant the role to an existing account from a trusted terminal with database access:

```bash
cd backend
venv/bin/python -m scripts.set_account_role your-admin@example.com admin
```

Use `user` to revoke the role or `super_admin` to grant access control. To provision a new Super Admin account, add `--new-account-password-file <private-path>` and keep the generated password file outside version control. Super Admin roles are managed from a trusted terminal. Signups always get the user role. Existing dashboard sessions use the account's current role.

The default generation provider is Gemini, with OpenAI as fallback. The Admin Dashboard can select Gemini, OpenAI, Claude, or Grok for either position. Save provider keys under **Admin Dashboard → Provider keys**, or configure them in `backend/.env`. Database keys override the environment values and are stored encrypted. The dashboard shows the status and source of a key. A missing key, provider failure, timeout, or unusable structured response can trigger the fallback. A valid unsupported answer or a provider refusal returns the normal unanswered result.

Embeddings are independent of generation. Set `EMBEDDING_PROVIDER=gemini` for `gemini-embedding-001`, `openai` for `text-embedding-3-small`, or `tei` for a configured Hugging Face Text Embeddings Inference endpoint. Gemini and OpenAI use 768 dimensions in this app. When changing embedding providers or models, re-index the website and resave existing FAQs. The app compares vectors only when their embedding profiles match.


## Provider credentials and OTP login

Set `APP_ENCRYPTION_KEY` in the backend environment using the generation command in `backend/.env.example`. Keep the same key across restarts, replicas, and database restores. The database stores encrypted provider keys; the key that decrypts them stays in the backend environment.

Configure `SMTP_HOST`, `SMTP_FROM`, `SMTP_PORT`, `SMTP_SECURITY`, and any SMTP username and password in `backend/.env`. Use `starttls` or `ssl` with your mail provider. Existing accounts can choose **Password** or **Email OTP** on the sign-in screen. Email codes expire after 10 minutes and can be used once.

In **Admin Dashboard → Access control**, a Super Admin can assign individual account roles and choose whether the Admin role can view analytics, view or edit model settings, and manage provider keys. The server checks these permissions for each protected request.

## Knowledge PDFs

In **Knowledge → Knowledge PDFs**, the website owner can upload a text-based PDF up to 8 MB and 50 pages. PostgreSQL stores the extracted passages and pgvector embeddings under that website. The chatbot can use the contents in visitor answers and cite the filename and page. The original PDF binary is discarded after extraction. Scanned PDFs need a text layer before upload. The previous visitor-upload feature is retired. Its private sessions stay archived separately from new conversations.
