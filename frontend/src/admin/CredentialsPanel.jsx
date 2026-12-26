import { useEffect, useState } from 'react'
import { adminApi } from '../sites/api'

function ProviderCredential({ item, canStore, onChanged }) {
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState(null)

  async function update(remove) {
    setBusy(true)
    setNotice(null)
    try {
      if (remove) await adminApi.deleteCredential(item.provider)
      else await adminApi.saveCredential(item.provider, key)
      setKey('')
      setNotice({ text: remove ? 'Saved key removed.' : 'Key saved securely.' })
      await onChanged()
    } catch (error) {
      setNotice({ text: error.message, error: true })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="site-card admin-key-card" onSubmit={(event) => { event.preventDefault(); update(false) }}>
      <h2>{item.label}</h2>
      <p className={item.configured ? 'admin-configured' : 'admin-unconfigured'}>
        {item.source === 'database' ? item.configured ? 'Saved in PostgreSQL' : 'Saved key unavailable'
          : item.source === 'environment' ? 'Using backend environment key' : 'No key configured'}
      </p>
      <label htmlFor={`provider-${item.provider}`}>API key</label>
      <input id={`provider-${item.provider}`} type="password" autoComplete="off" spellCheck={false}
        value={key} onChange={(event) => setKey(event.target.value)} maxLength={4096} placeholder="Enter a new key" disabled={!canStore} />
      <div className="site-actions">
        <button type="submit" className="site-button" disabled={!canStore || busy || !key.trim()}>Save key</button>
        {item.source === 'database' && <button type="button" className="site-button-secondary" disabled={busy}
          onClick={() => update(true)}>Remove saved key</button>}
      </div>
      {notice && <span className={notice.error ? 'site-error' : undefined} role={notice.error ? 'alert' : 'status'}>{notice.text}</span>}
    </form>
  )
}

export default function CredentialsPanel() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    adminApi.credentials(controller.signal)
      .then((result) => { if (!controller.signal.aborted) setData(result) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [])

  async function refresh() {
    setData(await adminApi.credentials())
  }

  if (error) return <p className="site-error" role="alert">{error}</p>
  if (!data) return <p role="status">Loading provider keys…</p>

  return (
    <>
      {!data.storage_configured && <p className="site-error" role="alert">Set APP_ENCRYPTION_KEY on the backend to save keys.</p>}
      <div className="admin-model-grid">
        {data.providers.map((item) => (
          <ProviderCredential key={item.provider} item={item} canStore={data.storage_configured} onChanged={refresh} />
        ))}
      </div>
    </>
  )
}
