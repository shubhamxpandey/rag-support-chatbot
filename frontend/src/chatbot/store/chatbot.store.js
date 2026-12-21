import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { chatbotService } from '../services/chatbot.service.js'
import { playChatNotificationSound } from '../utils/chatbot.utils.js'

const DEFAULT_WELCOME_MESSAGE = {
  id: 'welcome-msg-1',
  sender: 'ai',
  text: "Hello! I am **CRM AI Assistant**, your intelligent CRM executive partner.\n\nYou can ask me anything about **Leads**, **Deals**, **To-Dos**, **Meetings**, or general CRM inquiries. Click any starter card below or enter your prompt!",
  timestamp: Date.now(),
  status: 'sent',
}

export const useChatbotStore = create(
  persist(
    (set, get) => ({
      messages: [DEFAULT_WELCOME_MESSAGE],
      isOpen: false,
      isMinimized: false,
      isFullScreen: false,
      unreadCount: 0,
      soundEnabled: true,
      isLoading: false,
      serverStatus: 'checking', // 'online' | 'offline' | 'checking'
      lastError: null,

      setServerStatus: (status) => set({ serverStatus: status }),

      toggleOpen: (forceState) => {
        const nextState = typeof forceState === 'boolean' ? forceState : !get().isOpen
        set({
          isOpen: nextState,
          isMinimized: false,
          unreadCount: nextState ? 0 : get().unreadCount,
        })
        if (nextState) {
          get().checkServerHealth()
        }
      },

      toggleMinimize: () => {
        set((state) => ({
          isMinimized: !state.isMinimized,
        }))
      },

      toggleFullScreen: () => {
        set((state) => ({
          isFullScreen: !state.isFullScreen,
        }))
      },

      toggleSound: () => {
        set((state) => ({
          soundEnabled: !state.soundEnabled,
        }))
      },

      checkServerHealth: async () => {
        set({ serverStatus: 'checking' })
        const health = await chatbotService.checkHealth()
        set({ serverStatus: health.status })
      },

      sendMessage: async (text) => {
        const trimmed = (text || '').trim()
        if (!trimmed) return

        const userMsg = {
          id: `user-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          sender: 'user',
          text: trimmed,
          timestamp: Date.now(),
          status: 'sent',
        }

        set((state) => ({
          messages: [...state.messages, userMsg],
          isLoading: true,
          lastError: null,
        }))

        try {
          const res = await chatbotService.sendChatMessage(trimmed)
          const aiText = res.text || 'I received your request and processed it.'

          const aiMsg = {
            id: `ai-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
            sender: 'ai',
            text: aiText,
            timestamp: Date.now(),
            status: 'sent',
          }

          set((state) => ({
            messages: [...state.messages, aiMsg],
            isLoading: false,
            serverStatus: 'online',
            unreadCount: !state.isOpen ? state.unreadCount + 1 : 0,
          }))

          if (get().soundEnabled) {
            playChatNotificationSound()
          }
        } catch (error) {
          const errorMsg = {
            id: `err-${Date.now()}`,
            sender: 'ai',
            text: `**Connection Error:** ${error.message || 'Unable to connect to CRM AI Service.'}`,
            timestamp: Date.now(),
            status: 'error',
          }

          set((state) => ({
            messages: [...state.messages, errorMsg],
            isLoading: false,
            lastError: error.message || 'Error communicating with AI Assistant',
          }))
        }
      },

      setFeedback: (messageId, feedbackType) => {
        set((state) => ({
          messages: state.messages.map((msg) =>
            msg.id === messageId ? { ...msg, feedback: feedbackType } : msg,
          ),
        }))
      },

      clearHistory: () => {
        set({
          messages: [DEFAULT_WELCOME_MESSAGE],
          lastError: null,
          unreadCount: 0,
        })
      },
    }),
    {
      name: 'echttech_crm_chatbot_store_v1',
      partialize: (state) => ({
        messages: state.messages,
        soundEnabled: state.soundEnabled,
      }),
    },
  ),
)
