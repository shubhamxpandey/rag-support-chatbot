import { useEffect, useState } from 'react'

export default function Demo() {
  const [copied, setCopied] = useState(false)
  const embedUrl = new URL('/support-widget.js', window.location.origin).href
  const snippet = `<script async src="${embedUrl}"></script>`

  useEffect(() => {
    const script = document.createElement('script')
    script.src = embedUrl
    script.async = true
    document.head.append(script)
    return () => script.remove()
  }, [embedUrl])

  async function copySnippet() {
    try {
      await navigator.clipboard.writeText(snippet)
      setCopied(true)
    } catch {
      setCopied(false)
      document.getElementById('embed-code').select()
    }
  }

  return (
    <main className="support-demo">
      <nav aria-label="Support navigation">
        <a href="/">Website dashboard</a>
        <a href="/crm">CRM assistant</a>
        <a href="/inbox" className="support-primary" target="_blank" rel="noreferrer">Open agent inbox</a>
      </nav>
      <section>
        <h1>Website support</h1>
        <p>Open the chat bubble and send a test message. Reply from the agent inbox to see both sides of the conversation.</p>
      </section>
      <section className="support-embed-card">
        <h2>Install the widget</h2>
        <label htmlFor="embed-code">Paste this snippet before the closing body tag on your website.</label>
        <div>
          <input id="embed-code" readOnly value={snippet} />
          <button className="support-secondary" type="button" onClick={copySnippet}>{copied ? 'Copied' : 'Copy'}</button>
        </div>
      </section>
    </main>
  )
}
