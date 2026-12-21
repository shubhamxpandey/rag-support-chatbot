import { useState } from 'react'
import ChatbotWidget from './chatbot/components/ChatbotWidget.jsx'
import { useAuthStore } from './auth.store.js'

const App = () => {
  const accessToken = useAuthStore((state) => state.accessToken)
  const setAccessToken = useAuthStore((state) => state.setAccessToken)
  const [draftToken, setDraftToken] = useState(accessToken ?? '')

  const saveToken = () => {
    setAccessToken(draftToken.trim() || null)
  }

  return (
    <main className="standalone-chatbot-page">
      <section className="standalone-chatbot-page__setup">
        <h1>Standalone CRM AI Chatbot</h1>
        <p>
          Paste a valid CRM access token. The chatbot forwards this token to the CRM
          backend, so CRM permissions still control which records are visible.
        </p>
        <label htmlFor="crm-token">CRM access token</label>
        <textarea
          id="crm-token"
          value={draftToken}
          onChange={(event) => setDraftToken(event.target.value)}
          placeholder="Bearer token without the 'Bearer ' prefix"
          rows={4}
        />
        <button type="button" onClick={saveToken}>
          Save token
        </button>
        <span className={accessToken ? 'token-status token-status--saved' : 'token-status'}>
          {accessToken ? 'Token saved in this browser' : 'No token saved'}
        </span>
      </section>

      <ChatbotWidget />
    </main>
  )
}

export default App
