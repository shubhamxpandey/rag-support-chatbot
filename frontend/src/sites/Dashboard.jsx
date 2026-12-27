import { useCallback, useEffect, useMemo, useState } from 'react'
import { ArrowRightOutlined, CodeOutlined, DashboardOutlined, FileTextOutlined, GlobalOutlined, LogoutOutlined, MessageOutlined, SafetyCertificateOutlined, SettingOutlined, TeamOutlined } from '@ant-design/icons'
import AriaBrand from '../AriaBrand'
import { usePolling } from '../support/usePolling'
import { accountApi, websiteApi, websitesApi } from './api'
import ChatExample from './ChatExample'
import ConversationReview from './ConversationReview'
import DocumentManager from './DocumentManager'
import UrlValidation from './UrlValidation'
import Visitors from './Visitors'
import FaqManager from './FaqManager'
import WidgetSettings from './WidgetSettings'
import WebsiteDirectory, { IndexingStatus } from './WebsiteDirectory'
import './sites.css'
import './workspace.css'

const sections = [
  { id: 'overview', label: 'Overview', Icon: DashboardOutlined },
  { id: 'conversations', label: 'Conversations', Icon: MessageOutlined },
  { id: 'visitors', label: 'Visitors', Icon: TeamOutlined },
  { id: 'knowledge', label: 'Knowledge', Icon: FileTextOutlined },
  { id: 'widget', label: 'Widget settings', Icon: SettingOutlined },
  { id: 'install', label: 'Install', Icon: CodeOutlined },
]

const websiteUlidPattern = /^[0-7][0-9A-HJKMNP-TV-Z]{25}$/

function readWorkspaceRoute() {
  const params = new URLSearchParams(window.location.search)
  const siteParam = params.get('site')
  const siteId = siteParam?.toUpperCase()
  const invalidSiteLink = siteParam !== null && !websiteUlidPattern.test(siteId)
  return {
    directory: params.get('view') === 'websites' || invalidSiteLink,
    siteId: invalidSiteLink ? null : siteId,
    invalidSiteLink,
    section: sections.find(({ id }) => id === params.get('section'))?.id ?? 'overview',
  }
}

function workspaceUrl(siteId, section) {
  const params = new URLSearchParams()
  if (siteId) {
    params.set('site', siteId)
    if (section !== 'overview') params.set('section', section)
  } else {
    params.set('view', 'websites')
  }
  return `/?${params}`
}

export default function Dashboard() {
  const [account, setAccount] = useState(null)
  const [loading, setLoading] = useState(true)
  const [sessionError, setSessionError] = useState('')
  const [signingIn, setSigningIn] = useState(() => new URLSearchParams(window.location.search).has('signin'))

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
      setSigningIn(true)
      window.history.replaceState(null, '', '/?signin=1')
      setSessionError('')
    } catch (error) {
      setSessionError(error.message)
    }
  }

  if (account) return <Workspace key={account.id} account={account} onSignOut={signOut} sessionError={sessionError} />

  return (
    <main className="site-dashboard site-onboarding aria-glass aria-auth">
      <header className="site-dashboard-header">
        <AriaBrand />
        <button type="button" className="site-button-secondary" onClick={() => setSigningIn(!signingIn)}>
          {signingIn ? 'Create an account' : 'Sign in'}
        </button>
      </header>
      <div className="site-onboarding-layout">
        <section className="site-onboarding-intro">
          <h1>An AI chatbot for your website</h1>
          <p>Give visitors instant answers from your website, FAQs and documents.</p>
          <ChatExample />
        </section>
        {loading ? <div className="site-access" role="status">Opening ARIA…</div> : (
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

function Workspace({ account, onSignOut, sessionError }) {
  const [sites, setSites] = useState(null)
  const [error, setError] = useState('')
  const [route, setRoute] = useState(readWorkspaceRoute)
  const [conversationId, setConversationId] = useState(null)
  const selectionKey = `website-assistant:last-site:${account.id}`
  const requestedSite = sites?.find(({ id }) => id === route.siteId)
  const unavailable = Boolean(sites && route.siteId && !requestedSite)
  const activeSite = route.directory ? null : requestedSite

  useEffect(() => {
    const controller = new AbortController()
    function syncRoute() {
      const current = readWorkspaceRoute()
      if (current.invalidSiteLink) window.history.replaceState(null, '', workspaceUrl(null))
      setRoute(current)
      setConversationId(null)
    }
    window.addEventListener('popstate', syncRoute)
    websitesApi.list(controller.signal).then(({ sites: owned }) => {
      if (controller.signal.aborted) return
      const current = readWorkspaceRoute()
      if (current.invalidSiteLink) {
        syncRoute()
      } else if (!current.directory && !current.siteId && owned.length) {
        let lastSiteId
        try { lastSiteId = localStorage.getItem(selectionKey) } catch { /* Browser storage is optional. */ }
        const lastSite = owned.find(({ id }) => id === lastSiteId) ?? owned[0]
        window.history.replaceState(null, '', workspaceUrl(lastSite.id, current.section))
        syncRoute()
      }
      setSites(owned)
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message)
    })
    return () => {
      controller.abort()
      window.removeEventListener('popstate', syncRoute)
    }
  }, [selectionKey])

  useEffect(() => {
    if (!activeSite) return
    try { localStorage.setItem(selectionKey, activeSite.id) } catch { /* Browser storage is optional. */ }
  }, [activeSite, selectionKey])

  function navigate(siteId, section = 'overview', thread = null) {
    const url = workspaceUrl(siteId, section)
    if (`${window.location.pathname}${window.location.search}` !== url) window.history.pushState(null, '', url)
    setRoute(readWorkspaceRoute())
    setConversationId(thread)
  }

  function create(site) {
    setSites((current) => [...current, site])
    navigate(site.id, 'install')
  }

  const canAdminister = ['admin', 'super_admin'].includes(account.role)

  return (
    <main className="site-dashboard site-workspace user-workspace aria-glass aria-workspace">
      <aside className="site-workspace-sidebar workspace-sidebar">
        <AriaBrand />
        {sites?.length > 0 && (
          <label className="workspace-switcher">
            <span>Active website</span>
            <select aria-label="Select website" value={activeSite?.id ?? ''} onChange={(event) => navigate(event.target.value, activeSite ? route.section : undefined)}>
              {!activeSite && <option value="" disabled>Choose a website</option>}
              {sites.map((site) => <option value={site.id} key={site.id}>{site.name}</option>)}
            </select>
          </label>
        )}
        <nav className="site-dashboard-sections" aria-label="Website workspace">
          {activeSite && sections.map(({ id, label, Icon }) => (
            <button key={id} type="button" aria-current={route.section === id ? 'page' : undefined}
              onClick={() => navigate(activeSite.id, id)}>
              <Icon aria-hidden="true" /> {label}
            </button>
          ))}
          <button type="button" aria-current={sites && !activeSite ? 'page' : undefined} onClick={() => navigate(null)}>
            <GlobalOutlined aria-hidden="true" /> Your websites
          </button>
        </nav>
        <div className="workspace-account">
          <span className="workspace-avatar" aria-hidden="true">{account.email[0].toUpperCase()}</span>
          <span className="workspace-email" title={account.email}>{account.email}</span>
          {canAdminister && <a href="/admin"><SafetyCertificateOutlined aria-hidden="true" /> Admin dashboard</a>}
          <button type="button" onClick={onSignOut}><LogoutOutlined aria-hidden="true" /> Sign out</button>
        </div>
      </aside>
      <div className="workspace-main">
        {(error || sessionError) && <p className="site-error workspace-notice" role="alert">{error || sessionError}</p>}
        {!sites && !error && <p className="workspace-notice" role="status">Loading websites…</p>}
        {sites && (activeSite
          ? <SitePanel key={activeSite.id} siteId={activeSite.id} section={route.section}
              conversationId={conversationId} onNavigate={(section, thread) => navigate(activeSite.id, section, thread)} />
          : <WebsiteDirectory sites={sites} onOpen={navigate} onCreate={create} unavailable={unavailable}
              invalidSiteLink={route.invalidSiteLink}
              onDelete={(id) => setSites((current) => current.filter((site) => site.id !== id))}
              onRestore={(restored) => setSites((current) => [...current.filter((site) => site.id !== restored.id), restored])} />)}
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

function SitePanel({ siteId, section, conversationId, onNavigate }) {
  const api = useMemo(() => websiteApi(siteId), [siteId])
  const [site, setSite] = useState(null)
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

  if (!site) return <p className={`workspace-notice${error ? ' site-error' : ''}`} role={error ? 'alert' : 'status'}>{error || 'Loading website…'}</p>

  const snippet = `<script async src="${site.script_url}" data-site-key="${site.public_key}"></script>`
  const statusText = {
    idle: 'Waiting for the first crawl',
    running: 'Crawling and indexing website pages…',
    ready: 'Website indexing complete',
    error: 'The latest crawl needs attention',
  }

  return (
    <div className="workspace-content">
      <header className="workspace-page-header">
        <div>
          <h1>{site.name}</h1>
          <a className="workspace-domain-link" href={site.origin} target="_blank" rel="noreferrer">
            <GlobalOutlined aria-hidden="true" /> {new URL(site.origin).hostname}
          </a>
        </div>
        <IndexingStatus status={site.status} />
      </header>
      {section === 'overview' && <SiteOverview site={site} onNavigate={onNavigate} />}
      {section === 'install' && (
        <section className="site-card">
          <h2>Install the chatbot</h2>
          <p>Paste this snippet into your homepage before the closing body tag. Add it to your shared layout to show the chatbot on other pages.</p>
          <CopyValue id="public-widget-key" label="Public widget key" value={site.public_key} />
          <CopyValue id="site-snippet" label="Website embed code" value={snippet} multiline />
          <div className="site-install-actions">
            <UrlValidation url={site.origin} />
            <button type="button" className="site-button" onClick={() => onNavigate('knowledge')}>Open indexing</button>
          </div>
        </section>
      )}
      {section === 'widget' && <WidgetSettings api={api} siteName={site.name}
        initialSettings={site.widget} onSave={(widget) => setSite((current) => ({ ...current, widget }))} />}
      {section === 'conversations' && <ConversationReview key={conversationId ?? 'all'} api={api} initialConversation={conversationId} />}
      {section === 'visitors' && <Visitors api={api} onConversation={(id) => onNavigate('conversations', id)} />}
      {section === 'knowledge' && (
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
            <div className="site-indexed-pages">
              <h3>Indexed pages</h3>
              {site.pages.length ? (
                <table className="site-data-table">
                  <thead><tr><th scope="col">Page</th><th scope="col">Passages</th></tr></thead>
                  <tbody>
                    {site.pages.map((page) => (
                      <tr key={page.url}>
                        <td><a href={page.url} target="_blank" rel="noreferrer">{page.title}</a><small>{page.url}</small></td>
                        <td>{page.chunks}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : <p className="site-empty">No website pages indexed yet.</p>}
            </div>
          </section>
          <DocumentManager api={api} />
          <FaqManager api={api} />
        </>
      )}
    </div>
  )
}


function SiteOverview({ site, onNavigate }) {
  const ready = site.page_count > 0

  return (
    <>
      <section className="workspace-overview-feature">
        <div className="workspace-feature-copy">
          <h2>{ready ? 'Manage your website assistant' : 'Set up your website assistant'}</h2>
          <p>{ready
            ? 'Review what visitors ask and keep your answers up to date.'
            : 'Install the widget and index your website so ARIA can answer from your content.'}</p>
          <button type="button" className="site-button" onClick={() => onNavigate(ready ? 'conversations' : 'install')}>
            {ready ? 'Review conversations' : 'Install widget'} <ArrowRightOutlined aria-hidden="true" />
          </button>
        </div>
        <div className="workspace-feature-art" aria-hidden="true">
          <span>{ready ? <MessageOutlined /> : <CodeOutlined />}</span>
        </div>
      </section>
      <div className="workspace-overview-grid">
        <button type="button" className="workspace-overview-tile" onClick={() => onNavigate('knowledge')}>
          <span className="workspace-tile-icon"><FileTextOutlined aria-hidden="true" /></span>
          <strong>{site.page_count} indexed {site.page_count === 1 ? 'page' : 'pages'}</strong>
          <span>{site.indexed_at
            ? `Last indexed ${new Date(site.indexed_at * 1000).toLocaleDateString()}`
            : 'Website pages, FAQs and PDFs'}</span>
        </button>
        <button type="button" className="workspace-overview-tile" onClick={() => onNavigate('visitors')}>
          <span className="workspace-tile-icon"><TeamOutlined aria-hidden="true" /></span>
          <strong>Visitor activity</strong>
          <span>Recent visits and saved chats</span>
        </button>
        <button type="button" className="workspace-overview-tile" onClick={() => onNavigate('widget')}>
          <span className="workspace-tile-icon"><SettingOutlined aria-hidden="true" /></span>
          <strong>Widget settings</strong>
          <span>Branding, suggested questions and preview</span>
        </button>
      </div>
    </>
  )
}
