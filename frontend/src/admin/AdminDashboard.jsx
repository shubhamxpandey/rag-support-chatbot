import { useEffect, useState } from 'react'
import { BarChartOutlined, CheckCircleOutlined, FileTextOutlined, GlobalOutlined, KeyOutlined, MessageOutlined, QuestionCircleOutlined, SettingOutlined, TeamOutlined } from '@ant-design/icons'
import AriaBrand from '../AriaBrand'
import { adminApi } from '../sites/api'
import AccessPanel from './AccessPanel'
import CredentialsPanel from './CredentialsPanel'
import PermissionMatrix from './PermissionMatrix'
import '../sites/sites.css'
import './admin.css'

const sections = [
  { id: 'overview', label: 'Overview', title: 'Platform overview', icon: BarChartOutlined, permission: 'stats.read' },
  { id: 'models', label: 'Model settings', title: 'Model settings', icon: SettingOutlined, permission: 'models.read' },
  { id: 'credentials', label: 'Provider keys', title: 'Provider keys', icon: KeyOutlined, permission: 'credentials.manage' },
  { id: 'access', label: 'Access control', title: 'Access control', icon: TeamOutlined },
]

const formatNumber = new Intl.NumberFormat()
const dateLabel = new Intl.DateTimeFormat(undefined, {
  month: 'short', day: 'numeric', timeZone: 'UTC',
})

function formatDay(day) {
  return dateLabel.format(new Date(`${day}T00:00:00Z`))
}

function VisitorGraph({ daily }) {
  const [selected, setSelected] = useState(null)
  const maxVisitors = Math.max(1, ...daily.map(({ visitors }) => visitors))
  const active = daily.find(({ day }) => day === selected)

  return (
    <figure className="admin-graph">
      <figcaption>{active ? `${formatDay(active.day)} · ${formatNumber.format(active.visitors)} visitors` : 'Daily widget visitors · UTC'}</figcaption>
      <div className="admin-bars" role="group" aria-label="Daily widget visitors">
        {daily.map(({ day, visitors }) => (
          <button type="button" key={day} className="admin-bar"
            aria-label={`${formatDay(day)}: ${visitors} visitors`} aria-pressed={selected === day}
            title={`${formatDay(day)}: ${visitors}`} onClick={() => setSelected(day)}>
            <span style={{ height: `max(2px, ${visitors / maxVisitors * 100}%)` }} />
          </button>
        ))}
      </div>
      <div className="admin-graph-axis"><span>{formatDay(daily[0].day)}</span><span>{formatDay(daily.at(-1).day)}</span></div>
    </figure>
  )
}

function StatsPanel() {
  const [days, setDays] = useState(30)
  const [stats, setStats] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    adminApi.stats(days, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setStats(result) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [days])

  return (
    <>
      {error && <p className="site-error" role="alert">{error}</p>}
      {stats && (
        <dl className="admin-metrics">
          {[
            ['Total websites', stats.websites, GlobalOutlined], ['Indexed websites', stats.indexed_websites, FileTextOutlined],
            ['Accounts', stats.accounts, TeamOutlined], ['Conversations', stats.conversations, MessageOutlined],
            ['AI answers', stats.answered, CheckCircleOutlined], ['Unanswered', stats.unanswered, QuestionCircleOutlined],
          ].map(([label, value, Icon]) => (
            <div key={label} className="site-card">
              <dt><span className="aria-metric-icon" aria-hidden="true"><Icon /></span>{label}</dt>
              <dd>{formatNumber.format(value)}</dd>
            </div>
          ))}
        </dl>
      )}
      <section className="site-card">
        <header className="admin-panel-header">
          <div>
            <h2>Visitor activity</h2>
            {stats && <p>{formatNumber.format(stats.visitors_in_period)} widget visits in the selected period</p>}
          </div>
          <label>Period
            <select value={days} onChange={(event) => {
              setDays(Number(event.target.value))
              setStats(null)
              setError('')
            }}>
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
          </label>
        </header>
        {stats ? <VisitorGraph daily={stats.daily_visitors} /> : !error && <p role="status">Loading visitor activity…</p>}
        <p className="admin-graph-note">Each browser is counted once per website per UTC day when the widget loads.</p>
      </section>
    </>
  )
}

function ModelFields({ label, choice, providers, onChange, optional, disabled }) {
  const selected = providers.find(({ provider }) => provider === choice?.provider)
  return (
    <fieldset className="admin-model-fields" disabled={disabled}>
      <legend>{label}</legend>
      <label>Provider
        <select value={choice?.provider ?? ''} onChange={(event) => {
          const next = providers.find(({ provider }) => provider === event.target.value)
          onChange(next ? { provider: next.provider, model: next.default_model } : null)
        }}>
          {optional && <option value="">Disabled</option>}
          {providers.map(({ provider, label: name }) => <option key={provider} value={provider}>{name}</option>)}
        </select>
      </label>
      {selected && (
        <>
          <label>Model ID
            <input value={choice.model} onChange={(event) => onChange({ ...choice, model: event.target.value })}
              required maxLength={120} />
          </label>
          <span className={selected.configured ? 'admin-configured' : 'admin-unconfigured'}>
            {selected.configured ? 'API key configured' : 'API key required'}
          </span>
        </>
      )}
    </fieldset>
  )
}

function ModelSettings({ initial, onSave, editable }) {
  const [primary, setPrimary] = useState(initial.primary)
  const [fallback, setFallback] = useState(initial.fallback)
  const [working, setWorking] = useState(false)
  const [notice, setNotice] = useState(null)

  function choosePrimary(choice) {
    if (choice.provider === fallback?.provider) setFallback(primary)
    setPrimary(choice)
    setNotice(null)
  }

  async function save(event) {
    event.preventDefault()
    setWorking(true)
    setNotice(null)
    try {
      const settings = await adminApi.saveSettings({ primary, fallback })
      setPrimary(settings.primary)
      setFallback(settings.fallback)
      onSave(settings)
      setNotice({ text: 'Model settings saved.' })
    } catch (error) {
      setNotice({ text: error.message, error: true })
    } finally {
      setWorking(false)
    }
  }

  const compatible = primary.provider !== fallback?.provider
  return (
    <>
      <section className="site-card">
        <h2>Answer models</h2>
        <p>The fallback runs when the primary provider is unavailable or fails to return a usable response.</p>
        <form onSubmit={save}>
          <div className="admin-model-grid">
            <ModelFields label="Primary" choice={primary} providers={initial.providers} onChange={choosePrimary} disabled={!editable} />
            <ModelFields label="Fallback" choice={fallback} providers={initial.providers} optional disabled={!editable}
              onChange={(choice) => { setFallback(choice); setNotice(null) }} />
          </div>
          {!compatible && <p className="site-error" role="alert">Choose a different fallback provider.</p>}
          <button className="site-button" type="submit" disabled={!editable || working || !compatible}>
            {working ? 'Saving…' : 'Save model settings'}
          </button>
          {notice && <p className={notice.error ? 'site-error admin-notice' : 'admin-notice'} role="status">{notice.text}</p>}
        </form>
      </section>
      <section className="site-card">
        <h2>Embeddings</h2>
        <p><strong>{initial.embedding.model}</strong> · {initial.embedding.dimensions} dimensions</p>
        <p>Configured on the backend. Re-index pages and save FAQs again after changing the embedding model.</p>
        <span className={initial.embedding.configured ? 'admin-configured' : 'admin-unconfigured'}>
          {initial.embedding.configured ? 'Embedding provider configured' : 'Embedding provider requires configuration'}
        </span>
      </section>
    </>
  )
}

function ModelsPanel({ editable }) {
  const [initial, setInitial] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    adminApi.settings(controller.signal)
      .then((result) => { if (!controller.signal.aborted) setInitial(result) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [])

  if (error) return <p className="site-error" role="alert">{error}</p>
  if (!initial) return <p role="status">Loading model settings…</p>
  return <ModelSettings initial={initial} editable={editable} onSave={(models) => setInitial((current) => ({ ...current, ...models }))} />
}

export default function AdminDashboard() {
  const [access, setAccess] = useState(null)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState('overview')

  useEffect(() => {
    const controller = new AbortController()
    adminApi.access(controller.signal)
      .then((result) => { if (!controller.signal.aborted) setAccess(result) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure) })
    return () => controller.abort()
  }, [])

  if (!access) {
    return (
      <main className="site-dashboard site-onboarding aria-glass aria-auth">
        <section className="site-card site-website-list admin-access">
          <h1>Admin dashboard</h1>
          <p role={error ? 'alert' : 'status'}>{error?.message ?? 'Opening the admin dashboard…'}</p>
          {error && <a href={error.status === 401 ? '/?signin=1' : '/'}>
            {error.status === 401 ? 'Sign in' : 'Go to User Dashboard'}
          </a>}
        </section>
      </main>
    )
  }

  const available = sections.filter(({ permission }) =>
    permission ? access.permissions.includes(permission) : access.role === 'super_admin')
  const section = available.find(({ id }) => id === selected) ?? available[0]
  const Icon = section?.icon ?? SettingOutlined

  return (
    <main className="site-dashboard site-workspace admin-workspace aria-glass aria-workspace">
      <aside className="site-workspace-sidebar admin-rail">
        <AriaBrand href="/admin" />
        <nav className="site-dashboard-sections" aria-label="Admin sections">
          {available.map(({ id, label, icon: NavigationIcon }) => (
            <button key={id} type="button" aria-pressed={section?.id === id} onClick={() => setSelected(id)}>
              <NavigationIcon aria-hidden="true" /> {label}
            </button>
          ))}
        </nav>
        <a className="site-button-secondary site-dashboard-link site-lock" href="/">User dashboard</a>
      </aside>
      <div className="site-overview">
        <header className="admin-page-header">
          <span aria-hidden="true"><Icon /></span>
          <h1>{section?.title ?? 'Admin dashboard'}</h1>
        </header>
        {!section && <p>Your account has no platform permissions assigned.</p>}
        {section?.id === 'overview' && <StatsPanel />}
        {section?.id === 'models' && <ModelsPanel editable={access.permissions.includes('models.write')} />}
        {section?.id === 'credentials' && <CredentialsPanel />}
        {section?.id === 'access' && <><PermissionMatrix /><AccessPanel /></>}
      </div>
    </main>
  )
}
