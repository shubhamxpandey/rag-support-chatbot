import { useCallback, useEffect, useMemo, useState } from 'react'
import { CodeOutlined, FileTextOutlined, MessageOutlined, RobotOutlined, SettingOutlined } from '@ant-design/icons'
import { usePolling } from '../support/usePolling'
import { accountApi, websiteApi, websitesApi } from './api'
import ChatExample from './ChatExample'
import ConversationReview from './ConversationReview'
import FaqManager from './FaqManager'
import WidgetSettings from './WidgetSettings'
import './sites.css'

const sections = [
  { label: 'Install', Icon: CodeOutlined },
  { label: 'Knowledge', Icon: FileTextOutlined },
  { label: 'Widget settings', Icon: SettingOutlined },
  { label: 'Conversations', Icon: MessageOutlined },
]

function Brand() {
  return (
    <a className="site-brand" href="/">
      <span className="site-brand-icon" aria-hidden="true"><RobotOutlined /></span>
      Website Assistant
    </a>
  )
}

export default function Dashboard() {
  const [account, setAccount] = useState(null)
  const [loading, setLoading] = useState(true)
  const [sessionError, setSessionError] = useState('')
  const [signingIn, setSigningIn] = useState(() => new URLSearchParams(window.location.search).has('signin'))
  const [siteId, setSiteId] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    accountApi.me(controller.signal).then((user) => {
      if (!controller.signal.aborted) setAccount(user)
    }).catch((error) => {
      if (!controller.signal.aborted && error.status !== 401) setSessionError(error.message)
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [])

  async function signOut() {
    try {
      await accountApi.signOut()
      setAccount(null)
      setSiteId(null)
      setSigningIn(true)
      setSessionError('')
    } catch (error) {
      setSessionError(error.message)
    }
  }

  if (account && siteId) {
    return <SitePanel key={siteId} siteId={siteId} canAdminister={['admin', 'super_admin'].includes(account.role)} onBack={() => setSiteId(null)} />
  }
  if (account) return <WebsiteList account={account} onOpen={setSiteId} onSignOut={signOut} sessionError={sessionError} />

  return (
    <main className="site-dashboard site-onboarding">
      <header className="site-dashboard-header">
        <Brand />
        <button type="button" className="site-button-secondary" onClick={() => setSigningIn(!signingIn)}>
          {signingIn ? 'Create an account' : 'Sign in'}
        </button>
      </header>
      <div className="site-onboarding-layout">
        <section className="site-onboarding-intro">
          <h1>An AI chatbot for your website</h1>
          <p>Answer visitor questions using your pages and FAQs. Add a chat widget to your site with one snippet.</p>
          <ChatExample />
        </section>
        {loading ? <div className="site-access" role="status">Opening Website Assistant…</div> : (
          <AccountForm key={String(signingIn)} signingIn={signingIn} onAccess={setAccount} sessionError={sessionError} />
        )}
      </div>
    </main>
  )
}

function AccountForm({ signingIn, onAccess, sessionError }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [method, setMethod] = useState('password')
  const [email, setEmail] = useState('')
  const [codeSent, setCodeSent] = useState(false)
  const useOtp = signingIn && method === 'otp'

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      if (useOtp && !codeSent) {
        await accountApi.sendCode(email.trim())
        setCodeSent(true)
      } else if (useOtp) {
        onAccess(await accountApi.verifyCode(email.trim(), fields.get('code')))
      } else {
        const authenticate = signingIn ? accountApi.signIn : accountApi.signUp
        onAccess(await authenticate({ email: email.trim(), password: fields.get('password') }))
      }
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  function selectMethod(next) {
    setMethod(next)
    setCodeSent(false)
    setError('')
  }

  return (
    <section className="site-access">
      <h2>{signingIn ? 'Sign in to your dashboard' : 'Create your account'}</h2>
      <p>{signingIn ? 'Open your websites and manage their AI chatbots.' : 'Create an account to add a website and install your AI chatbot.'}</p>
      {signingIn && (
        <div className="site-auth-methods" role="group" aria-label="Sign-in method">
          <button type="button" aria-pressed={!useOtp} onClick={() => selectMethod('password')} disabled={busy}>Password</button>
          <button type="button" aria-pressed={useOtp} onClick={() => selectMethod('otp')} disabled={busy}>Email OTP</button>
        </div>
      )}
      <form className="site-fields" onSubmit={submit}>
        <label htmlFor="account-email">Email</label>
        <input id="account-email" name="email" type="email" autoComplete="email" maxLength={254}
          value={email} onChange={(event) => setEmail(event.target.value)} readOnly={useOtp && codeSent} required />
        {useOtp ? codeSent && (
          <>
            <label htmlFor="account-code">One-time code</label>
            <input id="account-code" name="code" inputMode="numeric" autoComplete="one-time-code"
              pattern="[0-9]{6}" maxLength={6} placeholder="6 digits" required />
            <small>If the account exists, check your email. The code expires after 10 minutes.</small>
            <button type="button" className="site-button-secondary" disabled={busy} onClick={() => setCodeSent(false)}>Change email or request another code</button>
          </>
        ) : (
          <>
            <label htmlFor="account-password">Password</label>
            <input id="account-password" name="password" type="password" minLength={12} maxLength={128}
              autoComplete={signingIn ? 'current-password' : 'new-password'} required />
            {!signingIn && <small>Use at least 12 characters.</small>}
          </>
        )}
        <button type="submit" className="site-button" disabled={busy}>
          {busy ? 'Please wait…' : useOtp && !codeSent ? 'Send code' : signingIn ? 'Sign in' : 'Create account'}
        </button>
      </form>
      {(error || sessionError) && <p role="alert" className="site-error">{error || sessionError}</p>}
    </section>
  )
}

function WebsiteList({ account, onOpen, onSignOut, sessionError }) {
  const [sites, setSites] = useState([])
  const [claiming, setClaiming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    websitesApi.list(controller.signal).then((result) => {
      if (!controller.signal.aborted) setSites(result.sites)
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message)
    })
    return () => controller.abort()
  }, [])

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const site = claiming
        ? await websitesApi.claim(String(fields.get('key')).trim())
        : await websitesApi.create({ name: fields.get('name'), url: fields.get('url') })
      onOpen(site.id)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="site-dashboard site-onboarding">
      <header className="site-dashboard-header">
        <Brand />
        <div className="site-actions">
          {['admin', 'super_admin'].includes(account.role) && <a className="site-button-secondary site-dashboard-link" href="/admin">Admin dashboard</a>}
          <button type="button" className="site-button-secondary" onClick={onSignOut}>Sign out</button>
        </div>
      </header>
      <div className="site-website-list">
        <header className="site-title">
          <h1>Your websites</h1>
          <p>{account.email}</p>
        </header>
        {sites.length > 0 && (
          <ul className="site-review-list">
            {sites.map((site) => (
              <li key={site.id}>
                <button type="button" className="site-button-secondary" onClick={() => onOpen(site.id)}>
                  <strong>{site.name}</strong>
                  <span>{site.origin}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <section className="site-card">
          <h2>{claiming ? 'Link an imported pilot website' : 'Add your website'}</h2>
          <form key={String(claiming)} className="site-fields" onSubmit={submit}>
            {claiming ? (
              <>
                <label htmlFor="legacy-key">Previous dashboard key</label>
                <input id="legacy-key" name="key" type="password" required maxLength={160} />
              </>
            ) : (
              <>
                <label htmlFor="site-name">Website name</label>
                <input id="site-name" name="name" maxLength={80} placeholder="Acme Store" required />
                <label htmlFor="site-url">Website URL</label>
                <input id="site-url" name="url" type="url" maxLength={2048} placeholder="https://www.example.com" required />
              </>
            )}
            <button type="submit" className="site-button" disabled={busy}>
              {busy ? 'Opening…' : claiming ? 'Link website' : 'Create website'}
            </button>
          </form>
          <button type="button" className="site-button-secondary site-import-toggle" disabled={busy}
            onClick={() => { setClaiming(!claiming); setError('') }}>
            {claiming ? 'Add a new website' : 'Link an imported website'}
          </button>
          {(error || sessionError) && <p role="alert" className="site-error">{error || sessionError}</p>}
        </section>
      </div>
    </main>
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

function SitePanel({ siteId, canAdminister, onBack }) {
  const api = useMemo(() => websiteApi(siteId), [siteId])
  const [site, setSite] = useState(null)
  const [section, setSection] = useState('Install')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async (signal, cancelled) => {
    try {
      const current = await api.site(signal)
      if (!cancelled.aborted) {
        setSite(current)
        setError('')
      }
    } catch (failure) {
      if (!cancelled.aborted) setError(failure.message)
    }
  }, [api])
  usePolling(load, !site || site.status === 'running')

  async function crawl() {
    setError('')
    setBusy(true)
    try {
      await api.crawl()
      setSite((current) => ({ ...current, status: 'running', error: null }))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  if (!site) {
    return (
      <main className="site-dashboard site-onboarding">
        <header className="site-dashboard-header"><Brand /></header>
        <p role="status">{error || 'Loading website…'}</p>
        <button type="button" className="site-button-secondary" onClick={onBack}>Your websites</button>
      </main>
    )
  }

  const snippet = `<script async src="${site.script_url}" data-site-key="${site.public_key}"></script>`
  const statusText = {
    idle: 'Waiting for the first crawl',
    running: 'Crawling and indexing website pages…',
    ready: 'Chatbot ready to answer questions',
    error: 'The latest crawl needs attention',
  }

  return (
    <main className="site-dashboard site-workspace">
      <aside className="site-workspace-sidebar">
        <Brand />
        <nav className="site-dashboard-sections" aria-label="Website settings">
          {sections.map(({ label, Icon }) => (
            <button key={label} type="button" aria-pressed={section === label} onClick={() => setSection(label)}>
              <Icon aria-hidden="true" />
              {label}
            </button>
          ))}
        </nav>
        {canAdminister && <a className="site-button-secondary site-dashboard-link" href="/admin">Admin dashboard</a>}
        <button type="button" className="site-button-secondary site-lock" onClick={onBack}>Your websites</button>
      </aside>
      <div className="site-overview">
        <header className="site-title">
          <h1>{site.name}</h1>
          <a href={site.origin} target="_blank" rel="noreferrer">{site.origin}</a>
        </header>
        {section === 'Install' && (
          <section className="site-card">
            <h2>Install the chatbot</h2>
            <p>Paste this snippet into your homepage before the closing body tag. Add it to your shared layout to show the chatbot on other pages.</p>
            <CopyValue id="public-widget-key" label="Public widget key" value={site.public_key} />
            <CopyValue id="site-snippet" label="Website embed code" value={snippet} multiline />
          </section>
        )}
        {section === 'Widget settings' && <WidgetSettings api={api} siteName={site.name}
          initialSettings={site.widget} onSave={(widget) => setSite((current) => ({ ...current, widget }))} />}
        {section === 'Conversations' && <ConversationReview api={api} />}
        {section === 'Knowledge' && (
          <>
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
            <FaqManager api={api} />
          </>
        )}
      </div>
    </main>
  )
}
