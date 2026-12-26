import { useCallback, useEffect, useRef, useState } from 'react'
import { CloseOutlined, MessageFilled } from '@ant-design/icons'
import { usePolling } from '../support/usePolling'
import { ChatPanel, chatTheme } from './ChatPanel'
import { sitesApi } from './api'
import PdfAttachments from './PdfAttachments'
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
  const [documents, setDocuments] = useState([])
  const [documentError, setDocumentError] = useState('')
  const [documentAction, setDocumentAction] = useState(null)
  const request = useRef(null)
  const sessionCache = useRef('')
  const widget = useRef(null)
  const launcher = useRef(null)
  const interacted = useRef(false)
  const loadingOlder = useRef(false)
  const host = site?.origin
  const hasKnowledge = Boolean(site?.ready || documents.some((document) => document.ready))

  useEffect(() => {
    if (!siteKey || window.parent === window) return
    const controller = new AbortController()

    function configure(event) {
      if (event.source !== window.parent || event.data?.type !== 'site-chat:host') return
      sitesApi.config(siteKey, event.origin, AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]))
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

  useEffect(() => {
    if (host && !session) {
      sessionCache.current ||= restoreSession() || newSession()
      setSession(sessionCache.current)
    }
  }, [host, session])

  useEffect(() => {
    if (host && session) sitesApi.visit(siteKey, host, session).catch(() => {})
  }, [host, session])

  const refreshConfig = useCallback(async (signal, cancelled) => {
    try {
      const data = await sitesApi.config(siteKey, host, signal)
      if (!cancelled.aborted) setSite(data)
    } catch {
      // Keep the last successful settings during service interruptions.
    }
  }, [host])
  usePolling(refreshConfig, Boolean(host && open && !site.ready))

  useEffect(() => {
    if (!host || !open) return
    const controller = new AbortController()
    refreshConfig(AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]), controller.signal)
    return () => controller.abort()
  }, [host, open, refreshConfig])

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
      if (!cancelled.aborted) setError(failure.message)
    }
  }, [host, session, loaded])

  const latest = turns.at(-1)
  usePolling(readThread, Boolean(open && host && session && (!loaded || latest?.status === 'pending') && !sending))

  useEffect(() => {
    if (host) window.parent.postMessage({ type: 'site-chat:resize', open }, host)
    if (interacted.current) (open ? widget.current?.querySelector('[aria-label="Close chat"]') : launcher.current)?.focus()
  }, [host, open])

  useEffect(() => {
    if (!open || !host || !session) return
    const controller = new AbortController()
    sitesApi.documents(siteKey, host, session, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setDocuments(data.documents) })
      .catch((failure) => { if (!controller.signal.aborted) setDocumentError(failure.message) })
    return () => controller.abort()
  }, [open, host, session])

  async function upload(file) {
    setDocumentError('')
    if (file.size > 8 * 1024 * 1024) {
      setDocumentError('Upload a PDF up to 8 MB.')
      return
    }
    setDocumentAction('upload')
    try {
      const document = await sitesApi.uploadDocument(siteKey, host, session, file)
      setDocuments((previous) => [...previous, document])
    } catch (failure) {
      setDocumentError(failure.message)
    } finally {
      setDocumentAction(null)
    }
  }

  async function removeDocument(id) {
    setDocumentError('')
    setDocumentAction('remove')
    try {
      await sitesApi.deleteDocument(siteKey, host, session, id)
      setDocuments((previous) => previous.filter((document) => document.id !== id))
    } catch (failure) {
      setDocumentError(failure.message)
    } finally {
      setDocumentAction(null)
    }
  }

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
    if (!message || !hasKnowledge || sending || documentAction) return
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
      setError(failure.message)
      setLoaded(false)
    } finally {
      setSending(null)
    }
  }

  if (!site) return null
  const { title, greeting, accent_color: accentColor, suggestions } = site.widget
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
          <ChatPanel title={title || site.name} accentColor={accentColor} suggestions={suggestions}
            greeting={hasKnowledge ? greeting || `Hi! Ask me a question about ${site.name}.` : 'Attach a PDF to ask a question while the website knowledge is being set up.'}
            turns={displayedTurns} draft={draft} onDraft={setDraft} onSend={send}
            ready={hasKnowledge && !documentAction && (!session || loaded)} working={Boolean(sending || latest?.status === 'pending')}
            attachments={<PdfAttachments documents={documents}
              busy={documentAction || (!session || sending || latest?.status === 'pending' ? 'waiting' : null)}
              error={documentError} onUpload={upload} onRemove={removeDocument} />}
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
