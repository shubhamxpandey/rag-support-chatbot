import { useState } from 'react'
import { websitesApi } from './api'

export default function UrlValidation({ url }) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)

  async function validate() {
    setBusy(true)
    setResult(null)
    try {
      const { origin } = await websitesApi.validate(url.trim())
      setResult({ message: `${origin} is reachable over HTTPS.` })
    } catch (failure) {
      setResult({ error: true, message: failure.message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="site-url-validation">
      <button type="button" className="site-button-secondary" disabled={!url.trim() || busy} onClick={validate}>
        {busy ? 'Validating…' : 'Validate URL'}
      </button>
      {result && <small role={result.error ? 'alert' : 'status'} className={result.error ? 'site-error' : 'site-validation-success'}>{result.message}</small>}
    </div>
  )
}
