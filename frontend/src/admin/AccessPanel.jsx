import { useEffect, useState } from 'react'
import { adminApi } from '../sites/api'

const pageSize = 25

function AccountRole({ account, onChange }) {
  const [role, setRole] = useState(account.role)
  const [working, setWorking] = useState(false)
  const [notice, setNotice] = useState(null)

  async function save(event) {
    event.preventDefault()
    setWorking(true)
    setNotice(null)
    try {
      const saved = await adminApi.setRole(account.id, role)
      onChange(saved)
      setRole(saved.role)
      setNotice({ text: 'Role saved.' })
    } catch (error) {
      setNotice({ text: error.message, error: true })
    } finally {
      setWorking(false)
    }
  }

  return (
    <li className="admin-access-row">
      <span className="admin-account-email">{account.email}</span>
      {account.role === 'super_admin' ? <span>Super Admin</span> : (
        <form className="site-actions" onSubmit={save}>
          <select aria-label={`Role for ${account.email}`} value={role} disabled={working} onChange={(event) => {
            setRole(event.target.value)
            setNotice(null)
          }}>
            <option value="user">User</option>
            <option value="admin">Admin</option>
          </select>
          <button type="submit" className="site-button-secondary" disabled={working || role === account.role}>
            {working ? 'Saving…' : 'Save role'}
          </button>
          {notice && <span className={notice.error ? 'site-error' : undefined} role={notice.error ? 'alert' : 'status'}>{notice.text}</span>}
        </form>
      )}
    </li>
  )
}

export default function AccessPanel() {
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    adminApi.accounts(offset, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setPage(result) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [offset])

  function changePage(nextOffset) {
    setPage(null)
    setError('')
    setOffset(nextOffset)
  }

  function updateAccount(account) {
    setPage((current) => ({
      ...current, accounts: current.accounts.map((previous) => previous.id === account.id ? account : previous),
    }))
  }

  return (
    <section className="site-card">
      <h2>Account roles</h2>
      <p>Admins can manage answer models and review platform stats. Super Admins can also manage account roles.</p>
      {error && <p className="site-error" role="alert">{error}</p>}
      {!page && !error && <p role="status">Loading accounts…</p>}
      {page && (
        <ul className="admin-access-list">
          {page.accounts.map((account) => <AccountRole key={account.id} account={account} onChange={updateAccount} />)}
        </ul>
      )}
      {(offset > 0 || page?.has_more) && (
        <div className="site-actions">
          <button type="button" className="site-button-secondary" disabled={!page || offset === 0}
            onClick={() => changePage(offset - pageSize)}>Previous</button>
          <button type="button" className="site-button-secondary" disabled={!page?.has_more}
            onClick={() => changePage(offset + pageSize)}>Next</button>
        </div>
      )}
    </section>
  )
}
