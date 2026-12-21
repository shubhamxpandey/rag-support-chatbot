import { useEffect, useRef, useState } from 'react'
import { Conversation } from './Conversation'
import { createVisitorKey, getVisitorKey } from './api'

const embedded = window.parent !== window

export default function Widget() {
  const [open, setOpen] = useState(false)
  const [opened, setOpened] = useState(false)
  const [token, setToken] = useState(getVisitorKey)
  const [thread, setThread] = useState(0)
  const closeButton = useRef(null)
  const launcher = useRef(null)

  useEffect(() => {
    if (embedded) window.parent.postMessage({ type: 'desk-support:resize', open }, '*')
    if (opened) (open ? closeButton : launcher).current?.focus()
  }, [open, opened])

  function newConversation(reset) {
    const key = createVisitorKey()
    setToken(key)
    if (reset) setThread((value) => value + 1)
    return key
  }

  return (
    <div className={`support-widget ${embedded ? 'support-widget-embedded' : ''}`}>
      {opened && (
        <section className="support-panel" hidden={!open} aria-label="Live support">
          <header className="support-panel-heading">
            <h1>Support</h1>
            <button type="button" ref={closeButton} className="support-close" onClick={() => setOpen(false)} aria-label="Close support chat">×</button>
          </header>
          <Conversation key={thread} token={token} active={open} onNewConversation={newConversation} />
        </section>
      )}
      {!open && (
        <button className="support-launcher" type="button" ref={launcher} onClick={() => { setOpened(true); setOpen(true) }} aria-label="Open support chat">
          <span aria-hidden="true">•••</span>
        </button>
      )}
    </div>
  )
}
