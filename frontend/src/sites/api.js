const configuredUrl = String(import.meta.env.VITE_CHATBOT_API_URL ?? '').trim()
const baseUrl = (import.meta.env.DEV ? '/chatbot-api' : configuredUrl || '/chatbot-api').replace(/\/$/, '')

async function call(path, { token, origin, body, signal, method = body ? 'POST' : 'GET', timeout = 12000 } = {}) {
  const response = await fetch(`${baseUrl}${path}`, {
    method,
    cache: 'no-store',
    credentials: origin ? 'omit' : 'include',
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
    const detail = typeof data?.detail === 'string' ? data.detail : 'The request could not be completed.'
    throw Object.assign(new Error(detail), { status: response.status })
  }
  return data
}

export const accountApi = {
  me: (signal) => call('/account/me', { signal }),
  signUp: (body) => call('/account/signup', { body }),
  signIn: (body) => call('/account/login', { body }),
  signOut: () => call('/account/logout', { method: 'POST' }),
}

export const websitesApi = {
  list: (signal) => call('/sites/admin', { signal }),
  create: (body) => call('/sites/admin', { body }),
  claim: (key) => call('/sites/admin/claim', { body: { key } }),
}

export function websiteApi(siteId) {
  const request = (path = '', options) => call(`/sites/admin/${siteId}${path}`, options)
  return {
    site: (signal) => request('', { signal }),
    crawl: () => request('/crawl', { method: 'POST' }),
    saveWidget: (body) => request('/widget', { body, method: 'PUT' }),
    faqs: (signal) => request('/faqs', { signal }),
    saveFaq: (id, body) => request(id ? `/faqs/${id}` : '/faqs', {
      body, method: id ? 'PUT' : 'POST', timeout: 30000,
    }),
    deleteFaq: (id) => request(`/faqs/${id}`, { method: 'DELETE' }),
    conversations: (unanswered, offset, signal) =>
      request(`/conversations?unanswered=${unanswered}&offset=${offset}`, { signal }),
    adminThread: (id, before, signal) =>
      request(`/conversations/${id}${before ? `?before=${before}` : ''}`, { signal }),
    preview: (message) => request('/preview', { body: { message }, timeout: 30000 }),
  }
}

export const sitesApi = {
  config: (key, origin, signal) => call(`/sites/public/${encodeURIComponent(key)}`, { origin, signal }),
  thread: (key, origin, token, before, signal) => call(
    `/sites/public/${encodeURIComponent(key)}/conversation${before ? `?before=${before}` : ''}`,
    { origin, token, signal },
  ),
  send: (key, origin, token, body) => call(`/sites/public/${encodeURIComponent(key)}/messages`, {
    origin, token, body, timeout: 70000,
  }),
}
