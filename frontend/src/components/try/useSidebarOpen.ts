import { useCallback, useState } from 'react'

const key = 'worksfr.try.sidebar'

function readOpen(): boolean {
  try {
    return window.localStorage.getItem(key) !== 'closed'
  } catch {
    return true
  }
}

/** Sidebar open state, remembered in localStorage. Open by default, and still works when storage is blocked. */
export function useSidebarOpen() {
  const [open, setOpen] = useState(readOpen)
  const toggle = useCallback(() => {
    setOpen(current => {
      const next = !current
      try {
        window.localStorage.setItem(key, next ? 'open' : 'closed')
      } catch {
        // Storage can be blocked or full. The choice then lasts for this visit only.
      }
      return next
    })
  }, [])
  return { open, toggle }
}
