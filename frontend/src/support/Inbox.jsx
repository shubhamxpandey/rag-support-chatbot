import { useCallback, useState } from 'react'
import { Conversation } from './Conversation'
import Knowledge from './Knowledge'
import { supportApi } from './api'
import { usePolling } from './usePolling'

export default function Inbox() {
  const [token, setToken] = useState('')
  return token ? <AgentInbox token={token} logout={() => setToken('')} /> : <SignIn onSignIn={setToken} />
}

function SignIn({ onSignIn }) {
  const [key, setKey] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function signIn(event) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await supportApi.inbox(key.trim(), 'open', 0)
      onSignIn(key.trim())
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="support-sign-in">
      <a href="/demo">Website demo</a>
      <h1>Agent inbox</h1>
      <form onSubmit={signIn}>
        <label htmlFor="agent-key">Agent access key</label>
        <input id="agent-key" type="password" value={key} onChange={(event) => setKey(event.target.value)} required />
        <button className="support-primary" type="submit" disabled={busy || !key.trim()}>Open inbox</button>
      </form>
      {error && <p className="support-error" role="alert">{error}</p>}
    </main>
  )
}

function AgentInbox({ token, logout }) {
  const [showKnowledge, setShowKnowledge] = useState(false)
  const [status, setStatus] = useState('open')
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState(null)
  const [queue, setQueue] = useState(null)
  const [error, setError] = useState('')
  const [mobileThread, setMobileThread] = useState(false)

  const load = useCallback(async (signal, cancelled) => {
    try {
      const result = await supportApi.inbox(token, status, offset, signal)
      if (cancelled.aborted) return
      if (offset && !result.conversations.length) {
        setOffset((value) => Math.max(0, value - 50))
      } else {
        setQueue(result)
      }
      setError('')
    } catch (failure) {
      if (!cancelled.aborted) setError(failure.message)
    }
  }, [token, status, offset])
  const refresh = usePolling(load, !showKnowledge)

  function changeQueue(nextStatus) {
    if (nextStatus === status) return
    setQueue(null)
    setStatus(nextStatus)
    setOffset(0)
  }

  return (
    <main className="support-inbox">
      <header className="support-inbox-header">
        <h1>Agent inbox</h1>
        <nav aria-label="Support navigation">
          <button className="support-secondary" type="button" aria-pressed={!showKnowledge} onClick={() => setShowKnowledge(false)}>Conversations</button>
          <button className="support-secondary" type="button" aria-pressed={showKnowledge} onClick={() => setShowKnowledge(true)}>Knowledge base</button>
          <a href="/demo">Website demo</a>
          <button className="support-secondary" type="button" onClick={logout}>Lock inbox</button>
        </nav>
      </header>
      {showKnowledge && <Knowledge token={token} />}
      <div hidden={showKnowledge} className={`support-inbox-body ${mobileThread ? 'support-inbox-thread-active' : ''}`}>
        <aside className="support-queue" aria-label="Conversation queue">
          <div className="support-queue-tabs">
            {['open', 'resolved'].map((item) => (
              <button key={item} type="button" aria-pressed={item === status} onClick={() => changeQueue(item)}>
                {item === 'open' ? 'Open' : 'Resolved'}
              </button>
            ))}
          </div>
          {error && <p role="status" className="support-error">{error}</p>}
          {!queue && !error && <p className="support-muted">Loading conversations…</p>}
          {queue?.conversations.length === 0 && <p className="support-muted">No {status} conversations.</p>}
          <ul>
            {queue?.conversations.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  aria-pressed={selected === item.id}
                  onClick={() => { setSelected(item.id); setMobileThread(true) }}
                >
                  <strong>Visitor #{item.id}</strong>
                  <time dateTime={item.updated_at}>
                    {new Date(item.updated_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </time>
                  <span>{item.preview}</span>
                </button>
              </li>
            ))}
          </ul>
          {(offset > 0 || queue?.has_more) && (
            <div className="support-pagination">
              <button className="support-secondary" type="button" disabled={!offset || !queue} onClick={() => { setQueue(null); setOffset(offset - 50) }}>Previous</button>
              <button className="support-secondary" type="button" disabled={!queue?.has_more} onClick={() => { setQueue(null); setOffset(offset + 50) }}>Next</button>
            </div>
          )}
        </aside>
        <div className="support-inbox-detail">
          {selected ? (
            <>
              <button className="support-back support-secondary" type="button" onClick={() => setMobileThread(false)}>Back to inbox</button>
              <Conversation key={selected} token={token} id={selected} active={!showKnowledge} onStatusChange={refresh} />
            </>
          ) : <p className="support-empty">Select a conversation to reply.</p>}
        </div>
      </div>
    </main>
  )
}
