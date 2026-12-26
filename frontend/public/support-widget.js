;(() => {
  const script = document.currentScript
  const siteKey = script?.dataset.siteKey
  if (!siteKey || document.querySelector('iframe[data-desk-support]')) return

  const widgetUrl = new URL('./site-widget', script.src)
  widgetUrl.searchParams.set('key', siteKey)
  const frame = document.createElement('iframe')
  frame.title = 'Support chat'
  frame.dataset.deskSupport = ''
  frame.src = widgetUrl.href
  Object.assign(frame.style, {
    position: 'fixed',
    right: 'max(12px, env(safe-area-inset-right))',
    bottom: 'max(12px, env(safe-area-inset-bottom))',
    width: '0',
    height: '0',
    border: '0',
    colorScheme: 'normal',
    zIndex: '2147483000',
  })

  window.addEventListener('message', (event) => {
    if (event.origin !== widgetUrl.origin || event.source !== frame.contentWindow) return
    if (event.data?.type === 'site-chat:ready') {
      frame.contentWindow.postMessage({ type: 'site-chat:host' }, widgetUrl.origin)
    }
    if (event.data?.type === 'site-chat:resize' && typeof event.data.open === 'boolean') {
      frame.style.width = event.data.open ? 'min(450px, calc(100vw - 24px))' : '80px'
      frame.style.height = event.data.open ? 'min(730px, calc(100dvh - 24px))' : '80px'
    }
  })

  const mount = () => document.body.append(frame)
  if (document.body) mount()
  else document.addEventListener('DOMContentLoaded', mount, { once: true })
})()
