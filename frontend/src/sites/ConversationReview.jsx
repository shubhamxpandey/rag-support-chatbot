import { useEffect, useState } from 'react'
import { ChatTranscript } from './ChatPanel'

function ReviewThread({ api, id }) {
  const [page, setPage] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    api.adminThread(id, null, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setPage(result) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [id, api])

  async function loadOlder() {
    setLoading(true)
    try {
      const earlier = await api.adminThread(id, page.turns[0].id)
      setPage({ ...earlier, turns: [...earlier.turns, ...page.turns] })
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
        <ChatTranscript turns={page.turns}>
          {page.has_more && <button type="button" className="site-chat-action" onClick={loadOlder} disabled={loading}>Load older messages</button>}
        </ChatTranscript>
      )}
    </section>
  )
}

export default function ConversationReview({ api }) {
  const [unanswered, setUnanswered] = useState(false)
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState(null)
  const [page, setPage] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    api.conversations(unanswered, offset, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setPage(result) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [api, unanswered, offset])

  function changePage(nextOffset) {
    setPage(null)
    setError('')
    setSelected(null)
    setOffset(nextOffset)
  }

  return (
    <section className="site-card">
      <h2>Conversations</h2>
      <label className="site-actions">
        <input type="checkbox" checked={unanswered} onChange={(event) => {
          changePage(0)
          setUnanswered(event.target.checked)
        }} />
        Only conversations with unanswered questions
      </label>
      {error && <p className="site-error" role="alert">{error}</p>}
      {page?.conversations.length === 0 && <p>No conversations to review.</p>}
      <div className="site-review-grid">
        <div>
          {page?.conversations.length > 0 && (
            <ul className="site-review-list">
              {page.conversations.map((item) => (
                <li key={item.id}>
                  <button type="button" className="site-button-secondary" aria-pressed={selected === item.id}
                    onClick={() => setSelected(item.id)}>
                    <span>{item.question}</span>
                    {item.outcome === 'unanswered' && <small>Unanswered</small>}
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
        {selected && <ReviewThread key={selected} api={api} id={selected} />}
      </div>
    </section>
  )
}
