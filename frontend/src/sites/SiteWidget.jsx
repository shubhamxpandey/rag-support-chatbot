import { useCallback, useEffect, useRef, useState } from 'react'
import { CloseOutlined, MessageFilled } from '@ant-design/icons'
import { usePolling } from '../support/usePolling'
import { ChatPanel, chatTheme } from './ChatPanel'
import { sitesApi } from './api'
import './sites.css'

const siteKey = new URLSearchParams(window.location.search).get('key')
const sessionStorageKey = `website-chat-session:${siteKey}`

function restoreSession() {
  try {
    return localStorage.getItem(sessionStorageKey) || ''
  } catch {
    return ''
  }
}

function newSession() {
  const token = crypto.randomUUID()
  try {
    localStorage.setItem(sessionStorageKey, token)
  } catch {
    // The current widget still works when the browser blocks iframe storage.
  }
  return token
}

function mergeTurns(previous, newest) {
  const byId = new Map(previous.map((turn) => [turn.id, turn]))
  for (const turn of newest) byId.set(turn.id, turn)
  return [...byId.values()].sort((first, second) => first.id - second.id)
}

export default function SiteWidget() {
  const [site, setSite] = useState(null)
  const [open, setOpen] = useState(false)
  const [session, setSession] = useState(restoreSession)
  const [turns, setTurns] = useState([])
  const [hasOlder, setHasOlder] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(null)
  const [error, setError] = useState('')
  const [pagePath, setPagePath] = useState(null)
  const request = useRef(null)
  const sessionCache = useRef('')
  const widget = useRef(null)
  const launcher = useRef(null)
  const interacted = useRef(false)
  const loadingOlder = useRef(false)
  const host = site?.origin
  const hasKnowledge = Boolean(site?.ready)

  useEffect(() => {
    if (!siteKey || window.parent === window) return
    const controller = new AbortController()

    function configure(event) {
      if (event.source !== window.parent || event.data?.type !== 'site-chat:host') return
      sitesApi.config(siteKey, event.origin, AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]))
        .then((data) => {
          if (controller.signal.aborted || data.origin !== event.origin) return
          const path = event.data.path
          if (typeof path === 'string' && path.length <= 512 && /^\/(?!\/)[^?#]*$/.test(path)) setPagePath(path)
          setSite(data)
        })
        .catch(() => {})
    }

    window.addEventListener('message', configure)
    window.parent.postMessage({ type: 'site-chat:ready' }, '*')
    return () => {
      controller.abort()
      window.removeEventListener('message', configure)
    }
  }, [])

  useEffect(() => {
    if (host && !session) {
      sessionCache.current ||= restoreSession() || newSession()
      setSession(sessionCache.current)
    }
  }, [host, session])

  useEffect(() => {
    if (host && session) sitesApi.visit(siteKey, host, session, pagePath).catch(() => {})
  }, [host, session, pagePath])

  const hideUnavailable = useCallback(() => {
    if (host) window.parent.postMessage({ type: 'site-chat:unavailable' }, host)
    setOpen(false)
    setSite(null)
  }, [host])

  const refreshConfig = useCallback(async (signal, cancelled) => {
    try {
      const data = await sitesApi.config(siteKey, host, signal)
      if (!cancelled.aborted) setSite(data)
    } catch (failure) {
      if (!cancelled.aborted && failure.status === 404) hideUnavailable()
    }
  }, [host, hideUnavailable])
  usePolling(refreshConfig, Boolean(host && open), site?.ready ? 15000 : 3000)

  const readThread = useCallback(async (signal, cancelled) => {
    try {
      const page = await sitesApi.thread(siteKey, host, session, null, signal)
      if (cancelled.aborted) return
      const saved = page.turns.find((turn) => turn.client_id === request.current?.client_id)
      if (saved?.reply) {
        request.current = null
        setError('')
      }
      setTurns((previous) => mergeTurns(previous, page.turns))
      if (!loaded) setHasOlder(page.has_more)
      setLoaded(true)
    } catch (failure) {
      if (cancelled.aborted) return
      if (failure.status === 404) hideUnavailable()
      else setError(failure.message)
    }
  }, [host, session, loaded, hideUnavailable])

  const latest = turns.at(-1)
  usePolling(readThread, Boolean(open && host && session && (!loaded || latest?.status === 'pending') && !sending))

  useEffect(() => {
    if (host) window.parent.postMessage({ type: 'site-chat:resize', open }, host)
    if (interacted.current) (open ? widget.current?.querySelector('[aria-label="Close chat"]') : launcher.current)?.focus()
  }, [host, open])

  async function loadOlder() {
    if (loadingOlder.current || !hasOlder) return
    loadingOlder.current = true
    try {
      const page = await sitesApi.thread(siteKey, host, session, turns[0].id)
      setTurns((previous) => mergeTurns(previous, page.turns))
      setHasOlder(page.has_more)
    } catch (failure) {
      setError(failure.message)
    } finally {
      loadingOlder.current = false
    }
  }

  async function send(value, clientId) {
    const message = value.trim()
    if (!message || !hasKnowledge || sending) return
    const pending = { client_id: clientId ?? crypto.randomUUID(), message }
    request.current = pending
    setSending(pending)
    setDraft('')
    setError('')
    const token = session || (sessionCache.current ||= restoreSession() || newSession())
    if (!session) setSession(token)
    try {
      const turn = await sitesApi.send(siteKey, host, token, pending)
      setTurns((previous) => mergeTurns(previous, [turn]))
      request.current = null
    } catch (failure) {
      if (failure.status === 404) hideUnavailable()
      else setError(failure.message)
      setLoaded(false)
    } finally {
      setSending(null)
    }
  }

  if (!site) return null
  const { title, subtitle, logo, greeting, accent_color: accentColor, suggestions } = site.widget
  const displayedTurns = sending && !turns.some((turn) => turn.client_id === sending.client_id)
    ? [...turns, { id: 'sending', client_id: sending.client_id, question: sending.message }]
    : turns
  const retry = error && request.current
    ? request.current
    : latest?.status === 'failed' ? { message: latest.question, client_id: latest.client_id } : null

  function toggle() {
    interacted.current = true
    if (!open) setLoaded(false)
    setOpen(!open)
  }

  return (
    <div className="site-widget" style={chatTheme(accentColor)}>
      {open && (
        <section className="site-widget-window" ref={widget} aria-label={`${title || site.name} chat`}>
          <ChatPanel title={title || site.name} subtitle={subtitle} logo={logo} accentColor={accentColor} suggestions={suggestions}
            greeting={hasKnowledge ? greeting || `Hi! Ask me a question about ${site.name}.` : 'This assistant is being set up. Please check back soon.'}
            turns={displayedTurns} draft={draft} onDraft={setDraft} onSend={send}
            ready={hasKnowledge && (!session || loaded)} working={Boolean(sending || latest?.status === 'pending')}
            error={error} onClose={toggle} onOlder={hasOlder ? loadOlder : null}
            onRetry={retry ? () => send(retry.message, retry.client_id) : null} />
        </section>
      )}
      <button className="site-widget-launcher" ref={launcher} type="button" onClick={toggle}
        aria-label={open ? 'Close website chatbot' : 'Open website chatbot'}>
        {open ? <CloseOutlined /> : <MessageFilled />}
      </button>
    </div>
  )
}
