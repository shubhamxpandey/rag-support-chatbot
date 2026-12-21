/**
 * Formats a timestamp into a user-friendly time string (e.g., "10:45 AM" or "Just now").
 */
export const formatChatTime = (timestamp) => {
  if (!timestamp) return ''
  const date = new Date(timestamp)
  if (isNaN(date.getTime())) return ''

  const now = new Date()
  const diffMinutes = Math.floor((now - date) / (1000 * 60))

  if (diffMinutes < 1) return 'Just now'
  if (diffMinutes < 60) return `${diffMinutes}m ago`

  const isToday =
    date.getDate() === now.getDate() &&
    date.getMonth() === now.getMonth() &&
    date.getFullYear() === now.getFullYear()

  if (isToday) {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }

  return date.toLocaleDateString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/**
 * Plays a gentle, pleasant Tawk.to-style chime notification using Web Audio API.
 * Requires no external audio files.
 */
export const playChatNotificationSound = () => {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext
    if (!AudioContext) return

    const ctx = new AudioContext()
    const now = ctx.currentTime

    // Oscillator 1 (Main tone)
    const osc1 = ctx.createOscillator()
    const gain1 = ctx.createGain()
    osc1.type = 'sine'
    osc1.frequency.setValueAtTime(587.33, now) // D5
    osc1.frequency.exponentialRampToValueAtTime(880, now + 0.1) // A5

    gain1.gain.setValueAtTime(0.15, now)
    gain1.gain.exponentialRampToValueAtTime(0.001, now + 0.35)

    osc1.connect(gain1)
    gain1.connect(ctx.destination)

    osc1.start(now)
    osc1.stop(now + 0.35)

    // Oscillator 2 (Harmonic shimmer)
    const osc2 = ctx.createOscillator()
    const gain2 = ctx.createGain()
    osc2.type = 'triangle'
    osc2.frequency.setValueAtTime(880, now + 0.08) // A5
    osc2.frequency.exponentialRampToValueAtTime(1174.66, now + 0.18) // D6

    gain2.gain.setValueAtTime(0.1, now + 0.08)
    gain2.gain.exponentialRampToValueAtTime(0.001, now + 0.45)

    osc2.connect(gain2)
    gain2.connect(ctx.destination)

    osc2.start(now + 0.08)
    osc2.stop(now + 0.45)
  } catch {
    // Silent catch if audio is blocked by autoplay policy
  }
}

/**
 * Exports the chat transcript as a downloadable text or JSON file.
 */
export const exportChatTranscript = (messages = [], format = 'txt') => {
  if (!messages || !messages.length) return

  let content = ''
  let filename = `echttech-ai-chat-${new Date().toISOString().slice(0, 10)}.${format}`
  let mimeType = 'text/plain'

  if (format === 'json') {
    content = JSON.stringify(
      messages.map((m) => ({
        sender: m.sender,
        text: m.text,
        timestamp: m.timestamp,
        status: m.status,
      })),
      null,
      2,
    )
    mimeType = 'application/json'
  } else {
    content = messages
      .map((m) => {
        const timeStr = m.timestamp ? new Date(m.timestamp).toLocaleString() : ''
        const senderLabel = m.sender === 'user' ? 'You' : 'CRM AI Assistant'
        return `[${timeStr}] ${senderLabel}:\n${m.text}\n`
      })
      .join('\n----------------------------------------\n\n')
  }

  const blob = new Blob([content], { type: `${mimeType};charset=utf-8;` })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.setAttribute('href', url)
  link.setAttribute('download', filename)
  link.style.visibility = 'hidden'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

/**
 * Lightweight markdown/text parser for formatting AI chatbot messages cleanly.
 */
export const formatMessageText = (text = '') => {
  if (typeof text !== 'string') return ''
  return text.trim()
}
