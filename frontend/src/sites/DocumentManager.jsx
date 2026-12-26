import { useEffect, useState } from 'react'
import { FilePdfOutlined, UploadOutlined } from '@ant-design/icons'

export default function DocumentManager({ api }) {
  const [documents, setDocuments] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    api.documents(controller.signal)
      .then((data) => { if (!controller.signal.aborted) setDocuments(data.documents) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [api])

  async function upload(file) {
    setError('')
    if (file.size > 8 * 1024 * 1024) {
      setError('Choose a PDF up to 8 MB.')
      return
    }
    setBusy('upload')
    try {
      const saved = await api.uploadDocument(file)
      setDocuments((current) => [...current, saved])
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy('')
    }
  }

  async function remove(id) {
    setBusy('remove')
    setError('')
    try {
      await api.deleteDocument(id)
      setDocuments((current) => current.filter((document) => document.id !== id))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy('')
    }
  }

  return (
    <section className="site-card">
      <div className="site-card-heading">
        <div>
          <h2>Knowledge PDFs</h2>
          <p>Upload PDFs you want this website’s chatbot to quote in visitor answers.</p>
        </div>
        <label className="site-button site-file-action">
          <UploadOutlined aria-hidden="true" /> Upload PDF
          <input type="file" aria-label="Upload PDF" accept=".pdf,application/pdf" disabled={Boolean(busy) || !documents}
            onChange={(event) => {
              const file = event.target.files?.[0]
              event.target.value = ''
              if (file) upload(file)
            }} />
        </label>
      </div>
      <small>Up to 8 MB and 50 pages. Use PDFs with selectable text.</small>
      {busy === 'upload' && <p role="status">Extracting and indexing the PDF…</p>}
      {error && <p role="alert" className="site-error">{error}</p>}
      {documents?.length === 0 && <p className="site-empty">No PDFs indexed.</p>}
      {documents?.length > 0 && (
        <ul className="site-document-list">
          {documents.map((document) => (
            <li key={document.id}>
              <FilePdfOutlined aria-hidden="true" />
              <div>
                <strong>{document.title}</strong>
                <small>{document.ready ? 'Indexed' : 'Upload again for the current embedding model'}</small>
              </div>
              <button type="button" className="site-button-secondary" disabled={Boolean(busy)}
                aria-label={`Remove ${document.title}`} onClick={() => remove(document.id)}>Remove</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
