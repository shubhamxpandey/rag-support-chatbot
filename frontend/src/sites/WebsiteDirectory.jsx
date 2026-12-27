import { useEffect, useRef, useState } from 'react'
import { ArrowRightOutlined, DeleteOutlined, GlobalOutlined, PlusOutlined, UndoOutlined } from '@ant-design/icons'
import { websitesApi } from './api'
import UrlValidation from './UrlValidation'

export const indexingLabels = {
  idle: 'Setup needed',
  running: 'Indexing',
  ready: 'Indexed',
  error: 'Needs attention',
}

export function IndexingStatus({ status }) {
  return <span className="workspace-status" data-status={status}>{indexingLabels[status]}</span>
}

function AddWebsite({ onCreate, onCancel }) {
  const [url, setUrl] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setSubmitting(true)
    setError('')
    try {
      onCreate(await websitesApi.create({ name: fields.get('name'), url }))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="site-card workspace-add">
      <h2>Add a website</h2>
      <form className="site-fields" onSubmit={submit}>
        <label htmlFor="site-name">Website name</label>
        <input id="site-name" name="name" maxLength={80} placeholder="Acme Store" required />
        <label htmlFor="site-url">Website URL</label>
        <input id="site-url" name="url" type="url" maxLength={2048} placeholder="https://www.example.com"
          value={url} onChange={(event) => setUrl(event.target.value)} required />
        <UrlValidation key={url} url={url} />
        {error && <p role="alert" className="site-error">{error}</p>}
        <div className="site-actions">
          <button type="submit" className="site-button" disabled={submitting}>{submitting ? 'Creating…' : 'Create website'}</button>
          {onCancel && <button type="button" className="site-button-secondary" onClick={onCancel} disabled={submitting}>Cancel</button>}
        </div>
      </form>
    </section>
  )
}

function DeleteWebsite({ site, onClose, onDelete }) {
  const dialog = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => element.close()
  }, [])

  async function remove() {
    setBusy(true)
    setError('')
    try {
      await websitesApi.remove(site.id)
      onDelete(site.id)
    } catch (failure) {
      setError(failure.message)
      setBusy(false)
    }
  }

  return (
    <dialog ref={dialog} className="workspace-delete-dialog" aria-labelledby="delete-website-title"
      onCancel={(event) => { event.preventDefault(); if (!busy) onClose() }}>
      <h2 id="delete-website-title">Delete {site.name}?</h2>
      <p>The embedded chatbot will stop serving responses. You can restore this website and its data from Deleted websites.</p>
      {error && <p className="site-error" role="alert">{error}</p>}
      <div className="site-actions">
        <button type="button" className="site-button-secondary" autoFocus onClick={onClose} disabled={busy}>Cancel</button>
        <button type="button" className="workspace-danger-button" onClick={remove} disabled={busy}>
          {busy ? 'Deleting…' : 'Delete website'}
        </button>
      </div>
    </dialog>
  )
}

function DeletedWebsites({ onRestore, onBack }) {
  const [sites, setSites] = useState(null)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    websitesApi.deleted(controller.signal)
      .then((data) => { if (!controller.signal.aborted) setSites(data.sites) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [])

  async function restore(site) {
    setBusy(site.id)
    setError('')
    setNotice('')
    try {
      const restored = await websitesApi.restore(site.id)
      onRestore(restored)
      setSites((current) => current.filter(({ id }) => id !== site.id))
      setNotice(`${site.name} restored.`)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(null)
    }
  }

  return (
    <section className="site-card">
      <div className="site-card-heading">
        <h2>Deleted websites</h2>
        <button type="button" className="site-button-secondary" onClick={onBack}>Back to active websites</button>
      </div>
      {error && <p className="site-error" role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {!sites && !error && <p role="status">Loading deleted websites…</p>}
      {sites?.length === 0 && <p className="site-empty">No deleted websites.</p>}
      {sites?.length > 0 && <ul className="workspace-deleted-list">
        {sites.map((site) => (
          <li key={site.id}>
            <div>
              <strong>{site.name}</strong>
              <small>{new URL(site.origin).hostname} · Deleted {new Date(site.deleted_at).toLocaleDateString()}</small>
            </div>
            <button type="button" className="site-button-secondary" aria-label={`Restore ${site.name}`}
              disabled={busy !== null} onClick={() => restore(site)}>
              <UndoOutlined aria-hidden="true" /> {busy === site.id ? 'Restoring…' : 'Restore'}
            </button>
          </li>
        ))}
      </ul>}
    </section>
  )
}

export default function WebsiteDirectory({ sites, onOpen, onCreate, unavailable, invalidSiteLink, onDelete, onRestore }) {
  const [adding, setAdding] = useState(false)
  const [showDeleted, setShowDeleted] = useState(false)
  const [pendingDelete, setPendingDelete] = useState(null)
  const [notice, setNotice] = useState('')

  function remove(id) {
    setNotice(`${pendingDelete.name} moved to Deleted websites.`)
    setPendingDelete(null)
    onDelete(id)
  }

  return (
    <div className="workspace-content">
      <header className="workspace-page-header">
        <div>
          <h1>Your websites</h1>
          <p>{sites.length} active {sites.length === 1 ? 'website' : 'websites'}</p>
        </div>
        <div className="site-actions">
          {!showDeleted && <button type="button" className="site-button-secondary" onClick={() => setShowDeleted(true)}>
            <DeleteOutlined aria-hidden="true" /> Deleted websites
          </button>}
          {!showDeleted && sites.length > 0 && !adding && <button type="button" className="site-button" onClick={() => setAdding(true)}>
            <PlusOutlined aria-hidden="true" /> Add website
          </button>}
        </div>
      </header>
      {showDeleted ? <DeletedWebsites onRestore={onRestore} onBack={() => { setNotice(''); setShowDeleted(false) }} /> : (
        <>
          {invalidSiteLink && <p role="status">Choose a website to open its new dashboard link.</p>}
          {unavailable && <p className="site-error" role="alert">This website isn’t available to your account.</p>}
          {notice && <p role="status">{notice}</p>}
          {sites.length > 0 && (
            <ul className="workspace-site-grid">
              {sites.map((site) => (
                <li key={site.id} className="workspace-site-entry">
                  <button type="button" className="workspace-site-card" onClick={() => onOpen(site.id)}>
                    <span className="workspace-tile-icon"><GlobalOutlined aria-hidden="true" /></span>
                    <strong>{site.name}</strong>
                    <span className="workspace-site-domain">{new URL(site.origin).hostname}</span>
                    <span className="workspace-site-card-footer">
                      <IndexingStatus status={site.status} />
                      <ArrowRightOutlined aria-hidden="true" />
                    </span>
                  </button>
                  <button type="button" className="workspace-site-delete" aria-label={`Delete ${site.name}`}
                    title="Delete website" onClick={() => setPendingDelete(site)}><DeleteOutlined aria-hidden="true" /></button>
                </li>
              ))}
            </ul>
          )}
          {(adding || sites.length === 0) && <AddWebsite onCreate={onCreate} onCancel={sites.length ? () => setAdding(false) : null} />}
        </>
      )}
      {pendingDelete && <DeleteWebsite site={pendingDelete} onClose={() => setPendingDelete(null)} onDelete={remove} />}
    </div>
  )
}
