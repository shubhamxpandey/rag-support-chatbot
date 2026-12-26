const configuredUrl = String(import.meta.env.VITE_CHATBOT_API_URL ?? '').trim()
const baseUrl = (import.meta.env.DEV ? '/chatbot-api' : configuredUrl || '/chatbot-api').replace(/\/$/, '')

async function call(path, { token, origin, body, signal, method = body ? 'POST' : 'GET', timeout = 12000 } = {}) {
  const isUpload = body instanceof FormData
  const response = await fetch(`${baseUrl}${path}`, {
    method,
    cache: 'no-store',
    credentials: origin ? 'omit' : 'include',
    signal: signal ?? AbortSignal.timeout(timeout),
    headers: {
      ...(token && { Authorization: `Bearer ${token}` }),
      ...(origin && { 'X-Embed-Origin': origin }),
      ...(body && !isUpload && { 'Content-Type': 'application/json' }),
    },
    body: isUpload ? body : body && JSON.stringify(body),
  })
  if (response.status === 204) return null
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
  sendCode: (email) => call('/account/otp/request', { body: { email } }),
  verifyCode: (email, code) => call('/account/otp/verify', { body: { email, code } }),
  signOut: () => call('/account/logout', { method: 'POST' }),
}

export const adminApi = {
  access: (signal) => call('/admin/access', { signal }),
  permissions: (signal) => call('/admin/permissions', { signal }),
  savePermissions: (permissions) => call('/admin/permissions', { method: 'PUT', body: { permissions } }),
  credentials: (signal) => call('/admin/credentials', { signal }),
  saveCredential: (provider, key) => call(`/admin/credentials/${provider}`, { method: 'PUT', body: { key } }),
  deleteCredential: (provider) => call(`/admin/credentials/${provider}`, { method: 'DELETE' }),
  settings: (signal) => call('/admin/settings', { signal }),
  saveSettings: (body) => call('/admin/settings', { method: 'PUT', body }),
  stats: (days, signal) => call(`/admin/stats?days=${days}`, { signal }),
  accounts: (offset, signal) => call(`/admin/accounts?offset=${offset}`, { signal }),
  setRole: (id, role) => call(`/admin/accounts/${id}/role`, { method: 'PATCH', body: { role } }),
}

export const websitesApi = {
  list: (signal) => call('/sites/admin', { signal }),
  deleted: (signal) => call('/sites/admin?deleted=true', { signal }),
  remove: (id) => call(`/sites/admin/${id}`, { method: 'DELETE' }),
  restore: (id) => call(`/sites/admin/${id}/restore`, { method: 'POST' }),
  create: (body) => call('/sites/admin', { body }),
  validate: (url) => call('/sites/admin/validate', { body: { url } }),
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
    documents: (signal) => request('/documents', { signal }),
    uploadDocument: (file) => {
      const body = new FormData()
      body.set('file', file)
      return request('/documents', { body, timeout: 180000 })
    },
    deleteDocument: (id) => request(`/documents/${id}`, { method: 'DELETE' }),
    visitors: (offset, signal) => request(`/visitors?offset=${offset}`, { signal }),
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
  visit: (key, origin, token, path) => call(`/sites/public/${encodeURIComponent(key)}/visit`, {
    origin, token, body: { path },
  }),
  send: (key, origin, token, body) => call(`/sites/public/${encodeURIComponent(key)}/messages`, {
    origin, token, body, timeout: 70000,
  }),
}
