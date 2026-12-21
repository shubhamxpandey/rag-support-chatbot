const configuredUrl = String(import.meta.env.VITE_CHATBOT_API_URL ?? '').trim()
const baseUrl = import.meta.env.DEV ? '/chatbot-api' : configuredUrl || '/chatbot-api'

async function request(path, token, { method = 'GET', body, signal, timeout = 12000 } = {}) {
  const response = await fetch(`${baseUrl.replace(/\/$/, '')}/support${path}`, {
    method,
    signal: signal ?? AbortSignal.timeout(timeout),
    cache: 'no-store',
    headers: {
      Authorization: `Bearer ${token}`,
      ...(body && { 'Content-Type': 'application/json' }),
    },
    body: body && JSON.stringify(body),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    const detail = typeof data?.detail === 'string' ? data.detail : 'Could not connect to live support.'
    throw Object.assign(new Error(detail), { status: response.status })
  }
  return data
}

export const supportApi = {
  inbox: (token, status, offset, signal) =>
    request(`/agent/conversations?status=${status}&offset=${offset}`, token, { signal }),
  thread: (token, id, after, signal) =>
    request(id ? `/agent/conversations/${id}?after=${after}` : `/visitor/conversation?after=${after}`, token, { signal }),
  send: (token, id, body) =>
    request(id ? `/agent/conversations/${id}/messages` : '/visitor/messages', token, { method: 'POST', body }),
  setStatus: (token, id, status) =>
    request(`/agent/conversations/${id}`, token, { method: 'PATCH', body: { status } }),
  knowledge: (token, signal) => request('/agent/knowledge', token, { signal }),
  saveArticle: (token, id, body) =>
    request(id ? `/agent/knowledge/${id}` : '/agent/knowledge', token, {
      method: id ? 'PUT' : 'POST', body, timeout: 30000,
    }),
  deleteArticle: (token, id) =>
    request(`/agent/knowledge/${id}`, token, { method: 'DELETE' }),
  draft: (token, id) =>
    request(`/agent/conversations/${id}/draft`, token, { method: 'POST', timeout: 50000 }),
}

export function getVisitorKey() {
  try {
    return localStorage.getItem('support-visitor-key') || ''
  } catch {
    return ''
  }
}

export function createVisitorKey() {
  const key = crypto.randomUUID()
  try {
    localStorage.setItem('support-visitor-key', key)
  } catch {
    // Some browsers block storage for embedded content. The open widget can still chat.
  }
  return key
}
