# Website Assistant

A standalone AI chatbot for websites. It answers visitor questions using the site’s indexed pages and FAQs.

## Set up the dashboard

Requires Node.js 22.12+, Python 3.10+, PostgreSQL, and a MongoDB replica set. The local Compose stack starts both databases.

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

1. Create an account using your email and a password of at least 12 characters. Add a website from **Your websites** using its name and exact public HTTPS origin.
2. Copy the embed snippet and paste it before the closing body tag on the website homepage. Put it in the shared layout to display the widget on other pages. The snippet contains the public website key.
3. In **Knowledge**, select **Verify and index website**. The backend checks the homepage for the snippet, reads `robots.txt`, discovers pages from sitemaps and internal links, and indexes their readable text. The dashboard reports the indexed pages. Use **Re-index website** after changing the source content.
4. Open the customer website and ask a question covered by one of those pages. The widget shows the reply with links to the source pages. Try asking about something missing from the website next.

## Configure and test the AI widget

- **Install** contains the embed snippet. Paste it in the website's shared layout.
- **Knowledge** has the website crawl controls and site-specific FAQs. FAQs can make the widget ready even before a website crawl. A failed recrawl keeps the previous index available.
- **Widget settings** has branding, suggested questions, and an interactive preview. Preview questions use the site's knowledge and AI allowance. They are excluded from visitor conversation history.
- **Conversations** shows the saved AI transcripts. Use the unanswered filter to find gaps in the site's knowledge.

The installed widget presents one AI conversation. Follow-up questions use recent answered turns, replies display their matched sources, and refreshing restores the transcript if the browser allows embedded storage. MongoDB stores visitor session digests and chat turns, including their source references. AI requests require a configured `GEMINI_API_KEY`.

For a shared demo that works for other visitors, host the frontend at a public HTTPS address. The customer site must serve the snippet in the homepage HTML for the crawler to verify it. A localhost snippet is for testing in your own browser.

## Follow one question through the system

| Step | What to inspect | Where it runs |
| --- | --- | --- |
| Discover and extract | Compare **Indexed pages** in the dashboard with the sitemap and the text rendered in the source HTML. The crawler reads server-rendered text. | `backend/app/sites/crawler.py` |
| Chunk and embed | Each page becomes short passages. Gemini converts passages into vectors, and PostgreSQL stores the vectors with their site ID and page URL. | `backend/app/sites/routes.py`, `backend/app/sites/store.py` |
| Retrieve | The question becomes a vector. Cosine similarity ranks passages from that site, and the system selects up to five relevant passages. | `backend/app/support/knowledge.py` |
| Answer and verify | Gemini receives the question and selected passages. The server requires a source citation to return the generated reply and saves the result in the visitor transcript. When evidence is missing, the widget gives a fallback. | `backend/app/sites/routes.py`, `frontend/src/sites/SiteWidget.jsx` |

To evaluate your first site, use a table of questions, expected answers, and expected source URLs. Include FAQs, paraphrases, and questions whose answer is absent. Check the retrieved source first. If retrieval finds the right source and the answer is still wrong, investigate the prompt and generation separately.

## Deploy the pilot

Run `npm run build` and serve `frontend/dist` over HTTPS. Serve `index.html` for `/` and `/site-widget`, with a fallback to `index.html` for old bookmarked paths. Proxy `/chatbot-api/*` to FastAPI on the same public origin, stripping the prefix, and include that origin in `CORS_ORIGINS`. Set `SITE_WIDGET_ORIGIN` to the same public frontend origin used by the snippet. Use persistent PostgreSQL and MongoDB deployments with authenticated connections. Restrict crawler egress to public networks.

It indexes up to 30 reachable pages per crawl on the exact registered HTTPS origin. It excludes pages blocked by robots rules and pages marked noindex. JavaScript-only content, signed-in pages, PDFs, other subdomains, and scheduled recrawls are outside the current indexing flow. Each site has an allowance of 60 public answer requests per hour. The crawler and embeddings run in-process, and an interrupted job can be retried from the dashboard.

## Import an existing SQLite pilot

Stop the old app before taking the SQLite snapshot. Set the destination URLs in `backend/.env`. The destination PostgreSQL website tables and MongoDB chat database must be empty.

```bash
cd backend
venv/bin/python -m scripts.migrate_sqlite /path/to/support.sqlite3
```

The importer keeps widget IDs, site settings, FAQs, indexed pages, and AI chat history. The source is read-only. After importing, sign in and use **Link an imported website** with that website’s old dashboard key once to attach it to your account. New websites use account ownership immediately.

## Tests

Run the tests from `backend/` with `venv/bin/python -m unittest discover -s tests -v`. Supply `TEST_DATABASE_URL` and `TEST_MONGODB_URI` to enable account, migration, and chat integration tests. Each integration test uses a temporary PostgreSQL schema and MongoDB database. The PostgreSQL test role needs permission to create schemas.
