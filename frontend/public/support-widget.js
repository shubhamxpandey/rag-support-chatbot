;(() => {
  const script = document.currentScript
  if (!script || document.querySelector('iframe[data-desk-support]')) return

  const siteKey = script.dataset.siteKey
  const widgetUrl = new URL(siteKey ? './site-widget' : './widget', script.src)
  if (siteKey) widgetUrl.searchParams.set('key', siteKey)
  const frame = document.createElement('iframe')
  frame.title = 'Support chat'
  frame.dataset.deskSupport = ''
  frame.src = widgetUrl.href
  const inset = 'max(12px, env(safe-area-inset-bottom))'
  Object.assign(frame.style, {
    position: 'fixed',
    right: 'max(12px, env(safe-area-inset-right))',
    bottom: inset,
    width: siteKey ? '0' : '60px',
    height: siteKey ? '0' : '60px',
    border: '0',
    colorScheme: 'normal',
    zIndex: '2147483000',
  })

  window.addEventListener('message', (event) => {
    if (event.origin !== widgetUrl.origin || event.source !== frame.contentWindow) return
    if (siteKey) {
      if (event.data?.type === 'site-chat:ready') {
        frame.contentWindow.postMessage({ type: 'site-chat:host' }, widgetUrl.origin)
      }
      if (event.data?.type === 'site-chat:resize' && typeof event.data.open === 'boolean') {
        frame.style.width = event.data.open ? 'min(450px, calc(100vw - 24px))' : '80px'
        frame.style.height = event.data.open ? 'min(730px, calc(100dvh - 24px))' : '80px'
      }
      return
    }
    if (event.data?.type !== 'desk-support:resize' || typeof event.data.open !== 'boolean') return
    frame.style.width = event.data.open ? 'min(380px, calc(100vw - 24px))' : '60px'
    frame.style.height = event.data.open ? 'min(530px, calc(100dvh - 24px))' : '60px'
  })
  const mount = () => document.body.append(frame)
  if (document.body) mount()
  else document.addEventListener('DOMContentLoaded', mount, { once: true })
})()
