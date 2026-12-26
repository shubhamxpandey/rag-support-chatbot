import { useState } from 'react'
import { ChatPanel } from './ChatPanel'

const MAX_IMAGE_FILE_SIZE = 2 * 1024 * 1024
const MAX_LOGO_SIDE = 128
const logoTypes = ['image/png', 'image/jpeg', 'image/webp']

async function prepareLogo(file) {
  if (!logoTypes.includes(file.type) || file.size > MAX_IMAGE_FILE_SIZE) {
    throw new Error('Choose a PNG, JPG or WebP image up to 2 MB.')
  }
  let bitmap
  try {
    bitmap = await createImageBitmap(file)
    const scale = Math.min(1, MAX_LOGO_SIDE / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(bitmap.width * scale))
    canvas.height = Math.max(1, Math.round(bitmap.height * scale))
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    return canvas.toDataURL('image/png')
  } catch {
    throw new Error('The logo could not be opened. Try another image.')
  } finally {
    bitmap?.close()
  }
}

export default function WidgetSettings({ api, siteName, initialSettings, onSave }) {
  const [title, setTitle] = useState(initialSettings?.title ?? '')
  const [subtitle, setSubtitle] = useState(initialSettings?.subtitle ?? 'AI assistant')
  const [logo, setLogo] = useState(initialSettings?.logo ?? null)
  const [readingLogo, setReadingLogo] = useState(false)
  const [imageError, setImageError] = useState('')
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

  async function selectLogo(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setImageError('')
    setNotice(null)
    setReadingLogo(true)
    try {
      setLogo(await prepareLogo(file))
    } catch (error) {
      setImageError(error.message)
    } finally {
      setReadingLogo(false)
    }
  }

  async function save(event) {
    event.preventDefault()
    setSaving(true)
    setNotice(null)
    try {
      const settings = await api.saveWidget({ title, subtitle, logo, greeting, accent_color: color, suggestions })
      setLogo(settings.logo)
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
          <label htmlFor="widget-subtitle">Header subtitle</label>
          <input id="widget-subtitle" value={subtitle} maxLength={60} onChange={(event) => setSubtitle(event.target.value)} />
          <label htmlFor="widget-logo">Website logo</label>
          <div className="site-widget-logo-field">
            <input id="widget-logo" type="file" accept="image/png,image/jpeg,image/webp"
              onChange={selectLogo} disabled={readingLogo || saving} />
            {logo && <button type="button" className="site-button-secondary" disabled={readingLogo || saving}
              onClick={() => { setLogo(null); setImageError(''); setNotice(null) }}>Remove logo</button>}
          </div>
          <small>PNG, JPG or WebP up to 2 MB. A square logo works best.</small>
          {imageError && <p className="site-error" role="alert">{imageError}</p>}
          <label htmlFor="widget-greeting">Greeting</label>
          <textarea id="widget-greeting" value={greeting} rows={2} maxLength={240} onChange={(event) => setGreeting(event.target.value)} />
          <label htmlFor="widget-color">Accent color</label>
          <input id="widget-color" type="color" value={color} onChange={(event) => setColor(event.target.value)} />
          <label htmlFor="widget-questions">Suggested questions</label>
          <textarea id="widget-questions" value={questions} rows={3} placeholder="One per line, up to three"
            onChange={(event) => setQuestions(event.target.value)} />
          {invalidSuggestions && <p className="site-error" role="alert">Use up to three questions of 120 characters or fewer.</p>}
          <button className="site-button" type="submit" disabled={saving || readingLogo || invalidSuggestions}>{saving ? 'Saving…' : 'Save settings'}</button>
          {notice && <p className={notice.error ? 'site-error' : undefined} role="status">{notice.text}</p>}
        </form>
        <div className="site-widget-preview">
          <h3>Preview</h3>
          <ChatPanel title={title || siteName} subtitle={subtitle} logo={logo} greeting={greeting || `Hi! Ask me a question about ${siteName}.`}
            accentColor={color} suggestions={suggestions.slice(0, 3)} turns={turn ? [turn] : []}
            draft={draft} onDraft={setDraft} onSend={test} working={working} error={previewError}
            headerButton={turn && <button type="button" aria-label="Reset preview" onClick={() => { setTurn(null); setPreviewError('') }} disabled={working}>Reset</button>} />
        </div>
      </div>
    </section>
  )
}
