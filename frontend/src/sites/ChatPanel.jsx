import { useEffect, useRef } from 'react'
import { RobotOutlined, SendOutlined } from '@ant-design/icons'

export function chatTheme(color = '#145a9a') {
  const [red, green, blue] = [1, 3, 5].map((offset) => {
    const channel = Number.parseInt(color.slice(offset, offset + 2), 16) / 255
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4
  })
  const luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
  return { '--chat-accent': color, '--chat-accent-text': luminance > 0.179 ? '#000' : '#fff' }
}

function ChatMessage({ text, sources, visitor }) {
  return (
    <div className={`site-message${visitor ? ' site-message-visitor' : ''}`}>
      {!visitor && <span className="site-message-avatar" aria-hidden="true"><RobotOutlined /></span>}
      <div className="site-message-bubble">
        <span className="site-message-text">{text}</span>
        {sources?.length > 0 && (
          <ul className="site-chat-sources" aria-label="Sources">
            {sources.map(({ title, url }) => (
              <li key={url ?? `faq-${title}`}>{url ? <a href={url} target="_blank" rel="noreferrer">{title}</a> : title}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

export function ChatTranscript({ turns, greeting, children, active = true }) {
  const log = useRef(null)
  const lastTurn = turns.at(-1)

  useEffect(() => {
    if (active && log.current) log.current.scrollTop = log.current.scrollHeight
  }, [active, lastTurn?.id, lastTurn?.reply, lastTurn?.status])

  return (
    <div className="site-chat-log" ref={log} role="log" aria-label="Chat messages">
      {children}
      {greeting && <ChatMessage text={greeting} />}
      {turns.map((turn) => (
        <div key={turn.client_id}>
          <ChatMessage text={turn.question} visitor />
          {turn.reply && <ChatMessage text={turn.reply} sources={turn.sources} />}
          {turn.status === 'failed' && <p className="site-chat-status">The AI service did not complete this reply.</p>}
        </div>
      ))}
    </div>
  )
}

export function ChatPanel({
  title, greeting, accentColor, suggestions = [], turns, draft, onDraft, onSend,
  ready = true, working = false, active = true, error, onClose, onRetry, onOlder, headerButton, attachments,
}) {
  return (
    <div className="site-chat-panel" style={chatTheme(accentColor)}>
      <header className="site-chat-heading">
        <span aria-hidden="true"><RobotOutlined /></span>
        <strong>{title}</strong>
        {headerButton}
        {onClose && <button type="button" aria-label="Close chat" onClick={onClose}>×</button>}
      </header>
      <ChatTranscript turns={turns} greeting={greeting} active={active}>
        {onOlder && <button type="button" className="site-chat-action" onClick={onOlder}>Load older messages</button>}
      </ChatTranscript>
      {ready && !turns.length && suggestions.length > 0 && (
        <div className="site-chat-suggestions">
          {suggestions.map((question) => (
            <button key={question} type="button" className="site-chat-action" disabled={working}
              onClick={() => onSend(question)}>{question}</button>
          ))}
        </div>
      )}
      {working && <p className="site-chat-status" role="status">Looking through the website…</p>}
      {error && <p className="site-chat-error" role="alert">{error}</p>}
      {onRetry && !working && (
        <button type="button" className="site-chat-action site-chat-retry" onClick={onRetry}>Retry question</button>
      )}
      {attachments}
      <form className="site-chat-composer" onSubmit={(event) => { event.preventDefault(); onSend(draft) }}>
        <textarea aria-label="Your question" placeholder="Ask about this website…" value={draft}
          rows={2} maxLength={1000} disabled={!ready || working} onChange={(event) => onDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              event.currentTarget.form.requestSubmit()
            }
          }} />
        <button type="submit" disabled={!ready || working || !draft.trim()} aria-label="Send question"><SendOutlined /></button>
      </form>
    </div>
  )
}
