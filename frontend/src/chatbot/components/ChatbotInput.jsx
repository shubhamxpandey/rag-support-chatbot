import { useState, useRef, useEffect } from 'react'
import { SendOutlined, ThunderboltFilled } from '@ant-design/icons'
import { useChatbotStore } from '../store/chatbot.store.js'

const MAX_CHAR_LENGTH = 1000

const ChatbotInput = () => {
  const [text, setText] = useState('')
  const textareaRef = useRef(null)
  const { sendMessage, isLoading, toggleMinimize } = useChatbotStore()

  const adjustTextareaHeight = () => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`
  }

  useEffect(() => {
    adjustTextareaHeight()
  }, [text])

  const handleSend = () => {
    const trimmed = text.trim()
    if (!trimmed || isLoading) return
    sendMessage(trimmed)
    setText('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    } else if (e.key === 'Escape') {
      e.preventDefault()
      toggleMinimize()
    }
  }

  const charCount = text.length

  return (
    <div className="crm-chatbot-input">
      <div className="crm-chatbot-input__box">
        <textarea
          ref={textareaRef}
          className="crm-chatbot-input__textarea"
          placeholder="Ask CRM AI about CRM leads, deals, todos..."
          value={text}
          maxLength={MAX_CHAR_LENGTH}
          rows={1}
          disabled={isLoading}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
        />

        <button
          type="button"
          className="crm-chatbot-input__send-btn"
          disabled={!text.trim() || isLoading}
          onClick={handleSend}
          title="Send message (Enter)"
        >
          <SendOutlined />
        </button>
      </div>

      <div className="crm-chatbot-input__footer">
        <span className="crm-chatbot-input__attribution">
          <ThunderboltFilled className="crm-chatbot-input__bolt" /> Powered by{' '}
          <strong>CRM AI</strong> • Live Executive Assistant
        </span>

        <span className="crm-chatbot-input__counter">
          {charCount}/{MAX_CHAR_LENGTH}
        </span>
      </div>
    </div>
  )
}

export default ChatbotInput
