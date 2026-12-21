import { useCallback, useEffect, useRef, useState } from 'react'
import { supportApi } from './api'
import { usePolling } from './usePolling'

export function Conversation({ token, id, active = true, onNewConversation, onStatusChange }) {
  const [messages, setMessages] = useState([])
  const [conversation, setConversation] = useState(null)
  const [loading, setLoading] = useState(Boolean(token))
  const [draft, setDraft] = useState('')
  const [pollError, setPollError] = useState('')
  const [sendError, setSendError] = useState('')
  const [working, setWorking] = useState(false)
  const [suggestion, setSuggestion] = useState(null)
  const [drafting, setDrafting] = useState(false)
  const [draftError, setDraftError] = useState('')
  const cursor = useRef(0)
  const pending = useRef(null)
  const end = useRef(null)

  const load = useCallback(async (signal, cancelled) => {
    try {
      const result = await supportApi.thread(token, id, cursor.current, signal)
      if (cancelled.aborted) return
      setConversation(result.conversation)
      if (result.messages.length) {
        cursor.current = result.messages.at(-1).id
        setMessages((previous) => [...previous, ...result.messages])
      }
      setPollError('')
      return result.has_more
    } catch (error) {
      if (!cancelled.aborted && (id || error.status !== 404)) setPollError(error.message)
    } finally {
      if (!cancelled.aborted) setLoading(false)
    }
  }, [id, token])
  const refresh = usePolling(load, active && Boolean(token))

  useEffect(() => {
    if (active && end.current) end.current.parentElement.scrollTop = end.current.parentElement.scrollHeight
  }, [active, messages])

  async function send(event) {
    event.preventDefault()
    const body = draft.trim()
    if (!body || working || drafting) return

    setWorking(true)
    setSendError('')
    try {
      if (pending.current?.body !== body) pending.current = { client_id: crypto.randomUUID(), body }
      const visitorOrAgentToken = token || onNewConversation()
      await supportApi.send(visitorOrAgentToken, id, pending.current)
      pending.current = null
      setDraft('')
      setSuggestion(null)
    } catch (error) {
      setSendError(error.message)
    } finally {
      setWorking(false)
      refresh()
    }
  }

  async function toggleStatus() {
    setWorking(true)
    setSendError('')
    try {
      setConversation(await supportApi.setStatus(token, id, resolved ? 'open' : 'resolved'))
      setSuggestion(null)
      onStatusChange()
    } catch (error) {
      setSendError(error.message)
    } finally {
      setWorking(false)
      refresh()
    }
  }

  async function suggestReply() {
    setDrafting(true)
    setDraftError('')
    setSuggestion(null)
    try {
      setSuggestion(await supportApi.draft(token, id))
    } catch (error) {
      setDraftError(error.message)
    } finally {
      setDrafting(false)
    }
  }

  const resolved = conversation?.status === 'resolved'
  const ownSender = id ? 'agent' : 'visitor'

  return (
    <section className="support-thread" aria-label="Conversation">
      {id && (
        <header className="support-thread-heading">
          <h2>Visitor #{id}</h2>
          {conversation && (
            <button className="support-secondary" type="button" onClick={toggleStatus} disabled={working || drafting}>
              {resolved ? 'Reopen' : 'Resolve'}
            </button>
          )}
        </header>
      )}
      <div className="support-transcript" role="log" aria-label="Messages">
        {loading && <p className="support-muted">Loading conversation…</p>}
        {!id && !loading && !messages.length && (
          <div className="support-welcome">
            <h2>How can we help?</h2>
            <p>Send a message and check back here for a reply.</p>
          </div>
        )}
        {messages.map((message) => (
          <div key={message.id} className={`support-message ${message.sender === ownSender ? 'support-message-own' : ''}`}>
            <span>{message.sender === ownSender ? 'You' : id ? 'Visitor' : 'Support team'}</span>
            <p>{message.body}</p>
          </div>
        ))}
        <div ref={end} />
      </div>
      {pollError && <p className="support-error" role="status">{pollError}</p>}
      {sendError && <p className="support-error" role="alert">{sendError}</p>}
      {id && conversation && !resolved && (
        <div className="support-assist">
          <button className="support-secondary" type="button" onClick={suggestReply} disabled={drafting || working}>
            {drafting ? 'Drafting…' : 'Draft with AI'}
          </button>
          {draftError && <p className="support-error" role="alert">{draftError}</p>}
          {suggestion && (suggestion.reply ? (
            <div className="support-suggestion">
              <p>{suggestion.reply}</p>
              <details>
                <summary>Sources</summary>
                <ul>{suggestion.sources.map((source) => <li key={source.id}><strong>{source.title}</strong><p>{source.excerpt}</p></li>)}</ul>
              </details>
              <button
                className="support-secondary"
                type="button"
                onClick={() => { setDraft(suggestion.reply); setSuggestion(null) }}
                disabled={Boolean(draft.trim()) || working}
              >
                Use draft
              </button>
            </div>
          ) : <p className="support-muted" role="status">The knowledge base did not support a draft.</p>)}
        </div>
      )}
      {resolved ? (
        <div className="support-resolved">
          <p>This conversation is resolved.</p>
          {!id && <button className="support-secondary" type="button" onClick={() => onNewConversation(true)}>Start a new chat</button>}
        </div>
      ) : (
        <form className="support-composer" onSubmit={send}>
          <textarea
            aria-label={id ? 'Reply' : 'Message'}
            placeholder={id ? 'Write a reply…' : 'Write a message…'}
            rows={2}
            maxLength={4000}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            disabled={working}
          />
          <button className="support-primary" type="submit" disabled={working || drafting || !draft.trim() || (id && !conversation)}>
            Send
          </button>
        </form>
      )}
    </section>
  )
}
