import { useCallback, useState } from 'react'
import { usePolling } from '../support/usePolling'
import { sitesApi } from './api'
import './sites.css'

export default function Dashboard() {
  const [setup, setSetup] = useState(null)
  return (
    <main className="site-dashboard">
      <header className="site-dashboard-header">
        <a className="site-brand" href="/">Website Assistant</a>
        <nav aria-label="Navigation">
          <a href="/crm">CRM assistant</a>
          <a href="/inbox">Agent inbox</a>
          {setup && <button type="button" className="site-button-secondary" onClick={() => setSetup(null)}>Lock dashboard</button>}
        </nav>
      </header>
      {setup ? <SitePanel setup={setup} /> : <AccessForm onAccess={setSetup} />}
    </main>
  )
}

function AccessForm({ onAccess }) {
  const [existing, setExisting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const key = String(fields.get('key')).trim()
    setBusy(true)
    setError('')
    try {
      if (existing) {
        onAccess({ site: await sitesApi.site(key), owner_key: key })
      } else {
        onAccess({
          ...await sitesApi.create(key, { name: fields.get('name'), url: fields.get('url') }),
          showOwnerKey: true,
        })
      }
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="site-card site-access">
      <h1>{existing ? 'Open your dashboard' : 'Add your website'}</h1>
      <form key={String(existing)} className="site-fields" onSubmit={submit}>
        {!existing && (
          <>
            <label htmlFor="site-name">Website name</label>
            <input id="site-name" name="name" maxLength={80} placeholder="Acme Store" required />
            <label htmlFor="site-url">Website URL</label>
            <input id="site-url" name="url" type="url" maxLength={2048} placeholder="https://www.example.com" required />
          </>
        )}
        <label htmlFor="site-key">{existing ? 'Private dashboard key' : 'Enrollment key'}</label>
        <input id="site-key" name="key" type="password" autoComplete="off" required />
        <button type="submit" className="site-button" disabled={busy}>
          {busy ? 'Opening…' : existing ? 'Open dashboard' : 'Create website'}
        </button>
      </form>
      {error && <p role="alert" className="site-error">{error}</p>}
      <button type="button" className="site-link" disabled={busy} onClick={() => { setExisting(!existing); setError('') }}>
        {existing ? 'Add a new website' : 'I already have a dashboard key'}
      </button>
    </section>
  )
}

function CopyValue({ id, label, value, multiline }) {
  const [copied, setCopied] = useState(false)
  const props = { id, value, readOnly: true, spellCheck: false }

  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
    } catch {
      document.getElementById(id)?.select()
    }
  }

  return (
    <div className="site-copy-field">
      <label htmlFor={id}>{label}</label>
      <div>
        {multiline ? <textarea {...props} rows={3} /> : <input {...props} />}
        <button className="site-button-secondary" type="button" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
      </div>
    </div>
  )
}

function SitePanel({ setup }) {
  const [site, setSite] = useState(setup.site)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const token = setup.owner_key

  const load = useCallback(async (signal, cancelled) => {
    try {
      const current = await sitesApi.site(token, signal)
      if (!cancelled.aborted) {
        setSite(current)
        setError('')
      }
    } catch (failure) {
      if (!cancelled.aborted) setError(failure.message)
    }
  }, [token])
  usePolling(load, site.status === 'running')

  async function crawl() {
    setError('')
    setBusy(true)
    try {
      await sitesApi.crawl(token)
      setSite((current) => ({ ...current, status: 'running', error: null }))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  const snippet = `<script async src="${site.script_url}" data-site-key="${site.public_key}"></script>`
  const statusText = {
    idle: 'Waiting for the first crawl',
    running: 'Crawling and indexing website pages…',
    ready: 'Chatbot ready to answer questions',
    error: 'The latest crawl needs attention',
  }

  return (
    <div className="site-overview">
      <section className="site-title">
        <h1>{site.name}</h1>
        <a href={site.origin} target="_blank" rel="noreferrer">{site.origin}</a>
      </section>
      {setup.showOwnerKey && (
        <section className="site-card">
          <h2>Save your dashboard key</h2>
          <p>You’ll need this private key to open this dashboard again.</p>
          <CopyValue id="owner-key" label="Private dashboard key" value={token} />
        </section>
      )}
      <section className="site-card">
        <h2>Install the chatbot</h2>
        <p>Paste this snippet into your homepage before the closing body tag. Add it to your shared layout to show the chatbot on other pages.</p>
        <CopyValue id="public-widget-key" label="Public widget key" value={site.public_key} />
        <CopyValue id="site-snippet" label="Website embed code" value={snippet} multiline />
      </section>
      <section className="site-card">
        <h2>Website knowledge</h2>
        <p role="status">
          {statusText[site.status]}
          {site.page_count > 0 && ` · ${site.page_count} ${site.page_count === 1 ? 'page' : 'pages'} indexed`}
        </p>
        {site.indexed_at && <p>Last indexed {new Date(site.indexed_at * 1000).toLocaleString()}.</p>}
        {(site.error || error) && <p className="site-error" role="alert">{error || site.error}</p>}
        <button className="site-button" type="button" onClick={crawl} disabled={busy || site.status === 'running'}>
          {site.status === 'running' ? 'Indexing…' : site.page_count ? 'Re-index website' : 'Verify and index website'}
        </button>
        {site.pages?.length > 0 && (
          <details className="site-indexed-pages">
            <summary>Indexed pages</summary>
            <ul>
              {site.pages.map((page) => <li key={page.url}><a href={page.url} target="_blank" rel="noreferrer">{page.title}</a></li>)}
            </ul>
          </details>
        )}
      </section>
    </div>
  )
}
