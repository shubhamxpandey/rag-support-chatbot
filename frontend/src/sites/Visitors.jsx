import { useCallback, useState } from 'react'
import { usePolling } from '../support/usePolling'

export default function Visitors({ api, onConversation }) {
  const [page, setPage] = useState(null)
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState('')
  const refresh = usePolling(useCallback(async (signal, cancelled) => {
    try {
      const next = await api.visitors(offset, signal)
      if (!cancelled.aborted) {
        setPage(next)
        setError('')
      }
    } catch (failure) {
      if (!cancelled.aborted) setError(failure.message)
    }
  }, [api, offset]))

  function changePage(next) {
    setPage(null)
    setOffset(next)
  }

  return (
    <section className="site-card">
      <div className="site-card-heading">
        <div>
          <h2>Visitors</h2>
          <p>Visitor IDs identify browser sessions across visits when storage is available.</p>
        </div>
        <button type="button" className="site-button-secondary" onClick={refresh}>Refresh</button>
      </div>
      {error && <p role="alert" className="site-error">{error}</p>}
      {!page && !error && <p role="status">Loading visitors…</p>}
      {page?.visitors.length === 0 && <p className="site-empty">New widget visits will appear here.</p>}
      {page?.visitors.length > 0 && (
        <div className="site-table-scroll">
          <table className="site-data-table">
            <thead><tr><th scope="col">Visitor</th><th scope="col">Last seen</th><th scope="col">Conversation</th></tr></thead>
            <tbody>
              {page.visitors.map((visitor) => (
                <tr key={visitor.visitor_id}>
                  <td><strong>Visitor {visitor.visitor_id}</strong><small>{visitor.last_page}</small></td>
                  <td>{new Date(visitor.last_seen * 1000).toLocaleString()}
                    <small>First seen {new Date(visitor.first_seen * 1000).toLocaleString()}</small>
                  </td>
                  <td>{visitor.conversation_id
                    ? <button type="button" className="site-button-secondary" onClick={() => onConversation(visitor.conversation_id)}>View chat</button>
                    : <span>No messages</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(offset > 0 || page?.has_more) && (
        <div className="site-actions">
          <button type="button" className="site-button-secondary" onClick={() => changePage(offset - 20)} disabled={!offset || !page}>Previous</button>
          <button type="button" className="site-button-secondary" onClick={() => changePage(offset + 20)} disabled={!page?.has_more}>Next</button>
        </div>
      )}
    </section>
  )
}
