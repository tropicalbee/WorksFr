import { useEffect, useState } from 'react'

export function useDelayedFlag(active: boolean, delay = 300): boolean {
  const [elapsed, setElapsed] = useState(false)
  if (!active && elapsed) setElapsed(false)

  useEffect(() => {
    if (!active) return
    const timer = window.setTimeout(() => setElapsed(true), delay)
    return () => window.clearTimeout(timer)
  }, [active, delay])

  return active && elapsed
}
