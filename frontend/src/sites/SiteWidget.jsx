import { useCallback, useEffect, useRef, useState } from 'react'
import { CloseOutlined, MessageFilled, RobotOutlined, SendOutlined } from '@ant-design/icons'
import { usePolling } from '../support/usePolling'
import { sitesApi } from './api'
import '../chatbot/components/ChatbotWidget.scss'
import './sites.css'

const key = new URLSearchParams(window.location.search).get('key')

export default function SiteWidget() {
  const [site, setSite] = useState(null)
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState('')
  const [messages, setMessages] = useState([])
  const [pending, setPending] = useState('')
  const [error, setError] = useState('')
  const bottom = useRef(null)
  const launcher = useRef(null)
  const close = useRef(null)
  const interacted = useRef(false)

  useEffect(() => {
    if (!key || window.parent === window) return
    const controller = new AbortController()

    function configure(event) {
      if (event.source !== window.parent || event.data?.type !== 'site-chat:host') return
      sitesApi.config(key, event.origin, AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]))
        .then((data) => { if (!controller.signal.aborted && data.origin === event.origin) setSite(data) })
        .catch(() => {})
    }

    window.addEventListener('message', configure)
    window.parent.postMessage({ type: 'site-chat:ready' }, '*')
    return () => {
      controller.abort()
      window.removeEventListener('message', configure)
    }
  }, [])

  const host = site?.origin
  const refreshConfig = useCallback(async (signal, cancelled) => {
    try {
      const data = await sitesApi.config(key, host, signal)
      if (!cancelled.aborted) setSite(data)
    } catch {
      // The next poll can recover from a transient failure.
    }
  }, [host])
  usePolling(refreshConfig, Boolean(host && open && !site.ready))

  useEffect(() => {
    if (site) window.parent.postMessage({ type: 'site-chat:resize', open }, site.origin)
    if (interacted.current) (open ? close : launcher).current?.focus()
  }, [site, open])

  useEffect(() => {
    if (open && bottom.current) {
      const list = bottom.current.closest('[role="log"]')
      list.scrollTop = list.scrollHeight
    }
  }, [messages, pending, open])

  async function ask(event) {
    event.preventDefault()
    const question = draft.trim()
    if (!site.ready || !question || pending) return
    setError('')
    setPending(question)
    try {
      const result = await sitesApi.answer(key, site.origin, question)
      setMessages((previous) => [...previous, { sender: 'user', text: question }, { sender: 'ai', text: result.reply, sources: result.sources }])
      setDraft('')
    } catch (failure) {
      setError(failure.message)
    } finally {
      setPending('')
    }
  }

  if (!site) return null

  function toggle() {
    interacted.current = true
    setOpen(!open)
  }

  const greeting = {
    sender: 'ai',
    text: site.ready ? `Hi! Ask me a question about ${site.name}.` : 'The website knowledge base is being set up. Please check back shortly.',
  }

  return (
    <div className="crm-chatbot-wrapper site-chat">
      {open && (
        <section className="crm-chatbot-window" aria-label={`${site.name} website chat`}>
          <header className="crm-chatbot-header">
            <div className="crm-chatbot-header__brand">
              <span className="crm-chatbot-header__avatar"><RobotOutlined /></span>
              <strong>{site.name}</strong>
            </div>
            <button className="site-chat-close" ref={close} type="button" onClick={toggle} aria-label="Close chat"><CloseOutlined /></button>
          </header>
          <div className="crm-chatbot-window__body">
            <div className="crm-chatbot-message-list" role="log" aria-label="Chat messages">
              <div className="crm-chatbot-message-list__content">
                {[greeting, ...messages, ...(pending ? [{ sender: 'user', text: pending }] : [])].map((message, index) => (
                  <div key={index} className={`crm-chatbot-message crm-chatbot-message--${message.sender}`}>
                    {message.sender === 'ai' && <span className="crm-chatbot-message__avatar"><RobotOutlined /></span>}
                    <div className="crm-chatbot-message__body">
                      <div className="crm-chatbot-message__bubble">
                        <div className="site-chat-text">{message.text}</div>
                        {message.sources?.length > 0 && (
                          <ul className="site-chat-sources">
                            {message.sources.map((source) => (
                              <li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a></li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
                {pending && <p className="site-chat-status" role="status">Looking through the website…</p>}
                <div ref={bottom} />
              </div>
            </div>
            {error && <p className="site-chat-error" role="alert">{error}</p>}
            <form className="crm-chatbot-input" onSubmit={ask}>
              <div className="crm-chatbot-input__box">
                <textarea
                  className="crm-chatbot-input__textarea"
                  value={draft}
                  aria-label="Your question"
                  placeholder="Ask about this website…"
                  rows={2}
                  maxLength={1000}
                  disabled={!site.ready || Boolean(pending)}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                      event.preventDefault()
                      event.currentTarget.form.requestSubmit()
                    }
                  }}
                />
                <button className="crm-chatbot-input__send-btn" type="submit" disabled={!site.ready || !draft.trim() || Boolean(pending)} aria-label="Send question"><SendOutlined /></button>
              </div>
              <div className="crm-chatbot-input__footer"><span>AI website assistant</span><span>{draft.length}/1000</span></div>
            </form>
          </div>
        </section>
      )}
      <button className={`crm-chatbot-launcher ${open ? 'is-open' : ''}`} ref={launcher} type="button" onClick={toggle} aria-label={open ? 'Close website chatbot' : 'Open website chatbot'}>
        {open ? <CloseOutlined /> : <MessageFilled />}
      </button>
    </div>
  )
}
