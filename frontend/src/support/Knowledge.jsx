import { useEffect, useState } from 'react'
import { supportApi } from './api'

const blank = { title: '', body: '' }

export default function Knowledge({ token }) {
  const [articles, setArticles] = useState(null)
  const [edit, setEdit] = useState(blank)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    supportApi.knowledge(token, AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]))
      .then((result) => { if (!controller.signal.aborted) setArticles(result.articles) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [token])

  function select(article) {
    setEdit(article)
    setError('')
    setNotice('')
  }

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const saved = await supportApi.saveArticle(token, edit.id, { title: edit.title, body: edit.body })
      setArticles((previous) => edit.id
        ? previous.map((item) => item.id === saved.id ? saved : item)
        : [saved, ...previous])
      setEdit(saved)
      setNotice('Article saved and indexed.')
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    if (!window.confirm('Delete this article from the knowledge base?')) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await supportApi.deleteArticle(token, edit.id)
      setArticles((previous) => previous.filter((item) => item.id !== edit.id))
      setEdit(blank)
      setNotice('Article deleted.')
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="support-knowledge" aria-label="Knowledge base">
      <div className="support-knowledge-list">
        <div className="support-thread-heading">
          <h2>Knowledge base</h2>
          <button className="support-secondary" type="button" onClick={() => select(blank)} disabled={busy}>New article</button>
        </div>
        {!articles && !error && <p className="support-muted">Loading articles…</p>}
        {articles?.length === 0 && <p className="support-muted">Add your first support article.</p>}
        <ul>
          {articles?.map((article) => (
            <li key={article.id}>
              <button type="button" aria-pressed={edit.id === article.id} onClick={() => select(article)} disabled={busy}>
                {article.title}
              </button>
            </li>
          ))}
        </ul>
      </div>
      <form className="support-article-editor" onSubmit={save}>
        <h2>{edit.id ? 'Edit article' : 'New article'}</h2>
        <label htmlFor="article-title">Title</label>
        <input id="article-title" value={edit.title} maxLength={160} onChange={(event) => setEdit({ ...edit, title: event.target.value })} required disabled={busy} />
        <label htmlFor="article-body">Article</label>
        <textarea id="article-body" value={edit.body} maxLength={4000} rows={10} onChange={(event) => setEdit({ ...edit, body: event.target.value })} required disabled={busy} />
        <div className="support-article-actions">
          <button className="support-primary" type="submit" disabled={!articles || busy || !edit.title.trim() || !edit.body.trim()}>{busy ? 'Working…' : 'Save and index'}</button>
          {edit.id && <button className="support-secondary" type="button" onClick={remove} disabled={busy}>Delete article</button>}
        </div>
        {error && <p className="support-error" role="alert">{error}</p>}
        {notice && <p className="support-muted" role="status">{notice}</p>}
      </form>
    </section>
  )
}
