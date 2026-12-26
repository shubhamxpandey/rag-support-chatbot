import { DeleteOutlined, PaperClipOutlined } from '@ant-design/icons'

export default function PdfAttachments({ documents, busy, error, onUpload, onRemove }) {
  return (
    <div className="site-chat-documents">
      <label className={`site-chat-action site-pdf-upload${busy ? ' site-pdf-busy' : ''}`}>
        <PaperClipOutlined aria-hidden="true" /> Attach PDF
        <input type="file" accept=".pdf,application/pdf" aria-label="Attach PDF" disabled={Boolean(busy)}
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (file) onUpload(file)
            event.target.value = ''
          }} />
      </label>
      {busy === 'upload' && <span className="site-chat-status" role="status">Indexing PDF…</span>}
      {documents.length > 0 && (
        <ul aria-label="Attached PDFs">
          {documents.map((document) => (
            <li key={document.id}>
              <span title={document.title}>{document.title}{!document.ready && ' · Reattach to search'}</span>
              <button type="button" aria-label={`Remove ${document.title}`} disabled={Boolean(busy)}
                onClick={() => onRemove(document.id)}><DeleteOutlined aria-hidden="true" /></button>
            </li>
          ))}
        </ul>
      )}
      {error && <p className="site-chat-error" role="alert">{error}</p>}
      <small>PDFs up to 8 MB. Relevant excerpts can be sent to the configured AI provider.</small>
    </div>
  )
}
