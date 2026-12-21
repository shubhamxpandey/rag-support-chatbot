const configuredUrl = String(import.meta.env.VITE_CHATBOT_API_URL ?? '').trim()
const baseUrl = import.meta.env.DEV ? '/chatbot-api' : configuredUrl || '/chatbot-api'

async function call(path, { token, origin, body, signal, timeout = 12000 } = {}) {
  const response = await fetch(`${baseUrl.replace(/\/$/, '')}/sites${path}`, {
    method: body ? 'POST' : 'GET',
    cache: 'no-store',
    signal: signal ?? AbortSignal.timeout(timeout),
    headers: {
      ...(token && { Authorization: `Bearer ${token}` }),
      ...(origin && { 'X-Embed-Origin': origin }),
      ...(body && { 'Content-Type': 'application/json' }),
    },
    body: body && JSON.stringify(body),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'The request could not be completed.')
  }
  return data
}

export const sitesApi = {
  create: (token, body) => call('/admin/setup', { token, body }),
  site: (token, signal) => call('/admin/site', { token, signal }),
  crawl: (token) => call('/admin/crawl', { token, body: {} }),
  config: (key, origin, signal) => call(`/public/${encodeURIComponent(key)}`, { origin, signal }),
  answer: (key, origin, message) => call(`/public/${encodeURIComponent(key)}/answer`, {
    origin, body: { message }, timeout: 50000,
  }),
}
