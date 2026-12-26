import { useCallback, useEffect, useState } from 'react'

export function usePolling(load, active = true, interval = 3000) {
  const [revision, setRevision] = useState(0)
  const refresh = useCallback(() => setRevision((value) => value + 1), [])

  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    let timer

    const poll = async () => {
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12000)])
      const more = await load(signal, controller.signal)
      if (!controller.signal.aborted) timer = setTimeout(poll, more ? 0 : interval)
    }
    poll()

    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [active, load, revision, interval])

  return refresh
}
