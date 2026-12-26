import { useCallback, useState } from 'react'
import { usePolling } from '../support/usePolling'
import { ChatTranscript } from './ChatPanel'

function ReviewThread({ api, id }) {
  const [page, setPage] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  usePolling(useCallback(async (signal, cancelled) => {
    try {
      const result = await api.adminThread(id, null, signal)
      if (!cancelled.aborted) {
        setError('')
        setPage((current) => {
          if (!current || !result.turns.length) return result
          const first = result.turns[0].id
          const earlier = current.turns.filter((turn) => turn.id < first)
          return {
            ...result,
            turns: [...earlier, ...result.turns],
            has_more: earlier.length ? current.has_more : result.has_more,
          }
        })
      }
    } catch (failure) {
      if (!cancelled.aborted) setError(failure.message)
    }
  }, [id, api]))

  async function loadOlder() {
    setLoading(true)
    try {
      const earlier = await api.adminThread(id, page.turns[0].id)
      setPage((current) => ({ ...current, has_more: earlier.has_more, turns: [...earlier.turns, ...current.turns] }))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="site-review-thread" aria-label="Saved transcript">
      {error && <p className="site-error" role="alert">{error}</p>}
      {page && (
        <>
          <h3>Visitor {page.visitor_id}</h3>
          <ChatTranscript turns={page.turns}>
          {page.has_more && <button type="button" className="site-chat-action" onClick={loadOlder} disabled={loading}>Load older messages</button>}
          </ChatTranscript>
        </>
      )}
    </section>
  )
}

export default function ConversationReview({ api, initialConversation }) {
  const [unanswered, setUnanswered] = useState(false)
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState(initialConversation)
  const [page, setPage] = useState(null)
  const [error, setError] = useState('')

  const refresh = usePolling(useCallback(async (signal, cancelled) => {
    try {
      const result = await api.conversations(unanswered, offset, signal)
      if (!cancelled.aborted) {
        setPage(result)
        setError('')
      }
    } catch (failure) {
      if (!cancelled.aborted) setError(failure.message)
    }
  }, [api, unanswered, offset]))

  function changePage(nextOffset) {
    setPage(null)
    setError('')
    setSelected(null)
    setOffset(nextOffset)
  }

  return (
    <section className="site-card">
      <div className="site-card-heading">
        <h2>Conversations</h2>
        <button type="button" className="site-button-secondary" onClick={refresh}>Refresh</button>
      </div>
      <label className="site-actions">
        <input type="checkbox" checked={unanswered} onChange={(event) => {
          changePage(0)
          setUnanswered(event.target.checked)
        }} />
        Only conversations with unanswered questions
      </label>
      {error && <p className="site-error" role="alert">{error}</p>}
      {!page && !error && <p role="status">Loading conversations…</p>}
      {page?.conversations.length === 0 && <p className="site-empty">No conversations to review.</p>}
      <div className="site-review-grid">
        <div>
          {page?.conversations.length > 0 && (
            <ul className="site-review-list">
              {page.conversations.map((item) => (
                <li key={item.id}>
                  <button type="button" className="site-button-secondary" aria-pressed={selected === item.id}
                    onClick={() => setSelected(item.id)}>
                    <strong>Visitor {item.visitor_id}</strong>
                    <span>{item.question}</span>
                    <small>{new Date(item.created_at * 1000).toLocaleString()}
                      {item.outcome === 'unanswered' && ' · Unanswered'}</small>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {(offset > 0 || page?.has_more) && (
            <div className="site-actions">
              <button type="button" className="site-button-secondary" onClick={() => changePage(offset - 20)} disabled={!offset || !page}>Previous</button>
              <button type="button" className="site-button-secondary" onClick={() => changePage(offset + 20)} disabled={!page?.has_more}>Next</button>
            </div>
          )}
        </div>
        {selected
          ? <ReviewThread key={selected} api={api} id={selected} />
          : page?.conversations.length > 0 && <p className="site-empty">Choose a conversation to read its transcript.</p>}
      </div>
    </section>
  )
}
