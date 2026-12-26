import { useEffect, useState } from 'react'
import { adminApi } from '../sites/api'

export default function PermissionMatrix() {
  const [catalog, setCatalog] = useState(null)
  const [selected, setSelected] = useState([])
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    adminApi.permissions(controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return
        setCatalog(result.catalog)
        setSelected(result.permissions)
      })
      .catch((error) => { if (!controller.signal.aborted) setNotice({ text: error.message, error: true }) })
    return () => controller.abort()
  }, [])

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setNotice(null)
    try {
      const result = await adminApi.savePermissions(selected)
      setSelected(result.permissions)
      setNotice({ text: 'Admin permissions saved.' })
    } catch (error) {
      setNotice({ text: error.message, error: true })
    } finally {
      setBusy(false)
    }
  }

  function toggle(key, checked) {
    setSelected((current) => {
      const next = new Set(current)
      if (checked) next.add(key)
      else next.delete(key)
      if (key === 'models.write' && checked) next.add('models.read')
      if (key === 'models.read' && !checked) next.delete('models.write')
      return [...next]
    })
  }

  const grouped = Object.entries(catalog ?? {}).reduce((groups, [key, item]) => {
    (groups[item.group] ??= []).push({ key, ...item })
    return groups
  }, {})

  return (
    <section className="site-card">
      <h2>Admin permissions</h2>
      <p>Choose which platform actions accounts with the Admin role can perform.</p>
      {catalog && (
        <form className="admin-permission-form" onSubmit={save}>
          {Object.entries(grouped).map(([group, items]) => (
            <fieldset key={group}>
              <legend>{group}</legend>
              {items.map(({ key, label }) => (
                <label key={key}>
                  <input type="checkbox" checked={selected.includes(key)} disabled={busy}
                    onChange={(event) => toggle(key, event.target.checked)} />
                  {label}
                </label>
              ))}
            </fieldset>
          ))}
          <button className="site-button" type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save permissions'}</button>
        </form>
      )}
      {notice && <p className={notice.error ? 'site-error admin-notice' : 'admin-notice'} role={notice.error ? 'alert' : 'status'}>{notice.text}</p>}
    </section>
  )
}
