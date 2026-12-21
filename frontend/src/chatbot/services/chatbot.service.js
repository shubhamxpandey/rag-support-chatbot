import { useAuthStore } from '../../auth.store.js'

const configuredChatbotUrl = String(import.meta.env.VITE_CHATBOT_API_URL ?? '').trim()
const CHATBOT_API_URL = import.meta.env.DEV
  ? '/chatbot-api'
  : configuredChatbotUrl || 'http://localhost:8000'

const getHeaders = (includeAuth = true) => {
  const headers = {
    'Content-Type': 'application/json',
  }

  if (includeAuth) {
    const token = useAuthStore.getState().accessToken
    if (token) {
      headers['Authorization'] = `Bearer ${token}`
    }
  }

  return headers
}

export const chatbotService = {
  /**
   * Checks the health of the FastAPI Chatbot Service.
   */
  checkHealth: async () => {
    try {
      const response = await fetch(`${CHATBOT_API_URL}/health`, {
        method: 'GET',
        headers: getHeaders(false),
      })
      if (!response.ok) {
        return { status: 'offline' }
      }
      const data = await response.json().catch(() => ({}))
      return { ...data, status: 'online' }
    } catch {
      return { status: 'offline' }
    }
  },

  /**
   * Sends a chat prompt to the AI assistant endpoint (`/test-ai`).
   */
  sendChatMessage: async (messageText) => {
    const response = await fetch(`${CHATBOT_API_URL}/test-ai`, {
      method: 'POST',
      headers: getHeaders(true),
      body: JSON.stringify({ message: messageText }),
    })

    const contentType = response.headers.get('content-type') || ''
    const data = contentType.includes('application/json')
      ? await response.json()
      : { text: await response.text() }

    if (!response.ok) {
      const errorMsg =
        data?.detail || data?.message || data?.error || 'Failed to get response from AI assistant.'
      throw new Error(errorMsg)
    }

    return {
      text: typeof data === 'string' ? data : data?.text || data?.message || JSON.stringify(data),
      raw: data,
    }
  },

  /**
   * Searches todos via the chatbot service (`/test-todos`).
   */
  searchTodos: async (searchQuery = '') => {
    const url = `${CHATBOT_API_URL}/test-todos?search=${encodeURIComponent(searchQuery)}`
    const response = await fetch(url, {
      method: 'GET',
      headers: getHeaders(true),
    })

    const contentType = response.headers.get('content-type') || ''
    const data = contentType.includes('application/json')
      ? await response.json()
      : { text: await response.text() }

    if (!response.ok) {
      const errorMsg = data?.detail || data?.message || 'Failed to search todos.'
      throw new Error(errorMsg)
    }

    return data
  },
}
