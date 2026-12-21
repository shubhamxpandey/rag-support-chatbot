# Website Assistant

An embeddable website chatbot built from the existing CRM assistant. The website widget reuses the original blue header, message bubbles, and composer. Its answers come from the website it is installed on.

## Set up the dashboard

Requires Node.js 22.12+ and Python 3.10+ with SQLite 3.35+.

```bash
cp -n backend/.env.example backend/.env
npm run install:all
```

In `backend/.env`, set:

| Setting | Used for |
| --- | --- |
| `SITE_ENROLLMENT_KEY` | Private installation-wide invitation key for creating a website dashboard. Generate a value with `openssl rand -hex 32`. |
| `GEMINI_API_KEY` | Server-side embedding and answer generation. |
| `SITE_WIDGET_ORIGIN` | Origin serving the frontend, such as `https://chat.example.com`. Locally it defaults to `http://localhost:5173`. |
| `SUPPORT_DB_PATH` | Optional database location. The default is `backend/data/support.sqlite3`. |

Run `npm run dev` and open [the dashboard](http://localhost:5173/).

1. Enter a business name, the exact public HTTPS website hostname, and the enrollment key. Save the private dashboard key shown after creation. It opens only that website’s dashboard.
2. Copy the embed snippet and paste it before the closing body tag on the website homepage. Put it in the shared layout to display the widget on other pages. The snippet contains the public website key.
3. Select **Verify and index website**. The backend checks the homepage for the snippet, reads `robots.txt`, discovers pages from sitemaps and internal links, and indexes their readable text. The dashboard reports the indexed pages. Use **Re-index website** after changing the source content.
4. Open the customer website and ask a question covered by one of those pages. The widget shows the reply with links to the source pages. Try asking about something missing from the website next.

For a shared demo that works for other visitors, host the frontend at a public HTTPS address. The customer site must serve the snippet in the homepage HTML for the crawler to verify it. A localhost snippet is for testing in your own browser.

## Follow one question through the system

| Step | What to inspect | Where it runs |
| --- | --- | --- |
| Discover and extract | Compare **Indexed pages** in the dashboard with the sitemap and the text rendered in the source HTML. The crawler reads server-rendered text. | `backend/app/sites/crawler.py` |
| Chunk and embed | Each page becomes short passages. Gemini converts passages into vectors, and SQLite stores the vectors with their site ID and page URL. | `backend/app/sites/routes.py`, `backend/app/sites/store.py` |
| Retrieve | The question becomes a vector. Cosine similarity ranks passages from that site, and the system selects up to five relevant passages. | `backend/app/support/knowledge.py` |
| Answer and verify | Gemini receives the question and selected passages. The server requires a source citation to return the generated reply. When evidence is missing, the widget gives a fallback. | `backend/app/sites/routes.py`, `frontend/src/sites/SiteWidget.jsx` |

To evaluate your first site, use a table of questions, expected answers, and expected source URLs. Include FAQs, paraphrases, and questions whose answer is absent. Check the retrieved source first. If retrieval finds the right source and the answer is still wrong, investigate the prompt and generation separately.

## Deploy the pilot

Run `npm run build` and serve `frontend/dist` over HTTPS. Serve `index.html` for `/site-widget`, `/demo`, `/widget`, `/inbox`, and `/crm`. Proxy `/chatbot-api/*` to FastAPI with that prefix removed, or set `VITE_CHATBOT_API_URL` before building and include the hosted frontend origin in `CORS_ORIGINS`. Set `SITE_WIDGET_ORIGIN` to the same public frontend origin used by the snippet. Use a persistent volume for SQLite and egress rules that prevent crawler access to private networks.

The pilot uses enrollment keys and per-site dashboard credentials. It indexes up to 30 reachable pages per crawl on the exact registered HTTPS origin. It excludes pages blocked by robots rules and pages marked noindex. JavaScript-only content, signed-in pages, PDFs, other subdomains, and scheduled recrawls are outside the current indexing flow. Each site has an allowance of 60 public answer requests per hour. The crawler and embeddings run in-process, and an interrupted job can be retried from the dashboard.

## CRM assistant and human-support demo

- `/crm` opens the original CRM assistant. It requires a Gemini key, a CRM backend, and a CRM access token. Set `VITE_CHATBOT_API_URL` for production CRM access.
- `/demo` and `/inbox` run the earlier human chat demo. Set `SUPPORT_AGENT_TOKEN` to open the inbox. Its agent knowledge base can draft replies. The public website chatbot uses its own site-scoped crawl index and does not route visitor conversations into this demo inbox.

Run the API and crawler tests from `backend/` with `venv/bin/python -m unittest discover -s tests -v`.
