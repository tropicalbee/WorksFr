import { useEffect, useLayoutEffect, useRef } from 'react'
import { useLocation, useNavigationType } from 'react-router'
import { readPositions, restoreScroll, savePosition } from '@/lib/scrollRestore'

/**
 * Scrolls to the top when the pathname changes (hash links are left to the page that owns the target) and
 * brings back the saved position on back and forward. The first render is left alone, except that a
 * reload or a return to an entry with a saved position restores it.
 */
export function ScrollToTop() {
  const { pathname, hash, key } = useLocation()
  const navigationType = useNavigationType()
  const previous = useRef<string | null>(null)
  const current = useRef({ key, y: 0 })

  // The router restores positions itself; the browser's own restore would fight it.
  useEffect(() => {
    const before = window.history.scrollRestoration
    window.history.scrollRestoration = 'manual'
    let frame = 0
    const onScroll = () => {
      current.current.y = window.scrollY
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        savePosition(current.current.key, current.current.y)
      })
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
      window.history.scrollRestoration = before
    }
  }, [])

  // Before the new page is painted, store where the old one was left.
  useLayoutEffect(() => {
    if (current.current.key !== key) {
      savePosition(current.current.key, current.current.y)
      current.current = { key, y: 0 }
    }
  }, [key])

  useEffect(() => {
    const first = previous.current === null
    const changed = !first && previous.current !== pathname
    previous.current = pathname
    if (hash) return
    if (navigationType === 'POP') {
      const saved = readPositions()[key]
      if (saved !== undefined && saved > 0) return restoreScroll(saved)
    }
    if (changed) window.scrollTo(0, 0)
  }, [pathname, hash, key, navigationType])

  return null
}
