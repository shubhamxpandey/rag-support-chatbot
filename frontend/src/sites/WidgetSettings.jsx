import { useState } from 'react'
import { ChatPanel } from './ChatPanel'

export default function WidgetSettings({ api, siteName, initialSettings, onSave }) {
  const [title, setTitle] = useState(initialSettings?.title ?? '')
  const [greeting, setGreeting] = useState(initialSettings?.greeting ?? '')
  const [color, setColor] = useState(initialSettings?.accent_color ?? '#145a9a')
  const [questions, setQuestions] = useState((initialSettings?.suggestions ?? []).join('\n'))
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState(null)
  const [draft, setDraft] = useState('')
  const [turn, setTurn] = useState(null)
  const [working, setWorking] = useState(false)
  const [previewError, setPreviewError] = useState('')
  const suggestions = [...new Set(questions.split('\n').map((question) => question.trim()).filter(Boolean))]

  async function save(event) {
    event.preventDefault()
    setSaving(true)
    setNotice(null)
    try {
      const settings = await api.saveWidget({ title, greeting, accent_color: color, suggestions })
      onSave(settings)
      setNotice({ text: 'Widget settings saved.' })
    } catch (error) {
      setNotice({ text: error.message, error: true })
    } finally {
      setSaving(false)
    }
  }

  async function test(value) {
    const question = value.trim()
    if (!question || working) return
    const client_id = crypto.randomUUID()
    setTurn({ id: client_id, client_id, question })
    setDraft('')
    setPreviewError('')
    setWorking(true)
    try {
      const reply = await api.preview(question)
      setTurn({ id: client_id, client_id, question, ...reply })
    } catch (error) {
      setPreviewError(error.message)
    } finally {
      setWorking(false)
    }
  }

  const invalidSuggestions = suggestions.length > 3 || suggestions.some((question) => question.length > 120)

  return (
    <section className="site-card">
      <h2>Widget settings</h2>
      <div className="site-widget-editor">
        <form className="site-fields" onSubmit={save}>
          <label htmlFor="widget-title">Widget title</label>
          <input id="widget-title" value={title} placeholder={siteName} maxLength={80} onChange={(event) => setTitle(event.target.value)} />
          <label htmlFor="widget-greeting">Greeting</label>
          <textarea id="widget-greeting" value={greeting} rows={2} maxLength={240} onChange={(event) => setGreeting(event.target.value)} />
          <label htmlFor="widget-color">Accent color</label>
          <input id="widget-color" type="color" value={color} onChange={(event) => setColor(event.target.value)} />
          <label htmlFor="widget-questions">Suggested questions</label>
          <textarea id="widget-questions" value={questions} rows={3} placeholder="One per line, up to three"
            onChange={(event) => setQuestions(event.target.value)} />
          {invalidSuggestions && <p className="site-error" role="alert">Use up to three questions of 120 characters or fewer.</p>}
          <button className="site-button" type="submit" disabled={saving || invalidSuggestions}>{saving ? 'Saving…' : 'Save settings'}</button>
          {notice && <p className={notice.error ? 'site-error' : undefined} role="status">{notice.text}</p>}
        </form>
        <div className="site-widget-preview">
          <h3>Preview</h3>
          <ChatPanel title={title || siteName} greeting={greeting || `Hi! Ask me a question about ${siteName}.`}
            accentColor={color} suggestions={suggestions.slice(0, 3)} turns={turn ? [turn] : []}
            draft={draft} onDraft={setDraft} onSend={test} working={working} error={previewError}
            headerButton={turn && <button type="button" aria-label="Reset preview" onClick={() => { setTurn(null); setPreviewError('') }} disabled={working}>Reset</button>} />
        </div>
      </div>
    </section>
  )
}
