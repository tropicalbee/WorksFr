// Scroll positions per history entry, kept in sessionStorage, and a restore that waits for the page to be tall enough.

const STORAGE_KEY = 'worksfr:scroll'
const INTERRUPTS = ['wheel', 'touchstart', 'keydown', 'mousedown'] as const

export function readPositions(): Record<string, number> {
  try {
    const parsed: unknown = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? '{}')
    return parsed && typeof parsed === 'object' ? parsed as Record<string, number> : {}
  } catch {
    return {}
  }
}

export function savePosition(key: string, y: number) {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ ...readPositions(), [key]: Math.round(y) }))
  } catch {
    // Storage can be blocked; the page then just opens at the top.
  }
}

/**
 * Scrolls to `target` as soon as the page is tall enough, then keeps it there while the layout settles
 * (images, fonts, lazy routes). Gives up after `timeout` ms or when the visitor scrolls on their own.
 * Returns a function that stops it.
 */
export function restoreScroll(target: number, timeout = 3000): () => void {
  const start = performance.now()
  let frame = 0
  let stableFrames = 0

  const stop = () => {
    cancelAnimationFrame(frame)
    for (const type of INTERRUPTS) window.removeEventListener(type, stop)
  }
  const step = () => {
    const reachable = document.documentElement.scrollHeight - window.innerHeight >= target - 1
    if (reachable && Math.abs(window.scrollY - target) > 1) {
      window.scrollTo(0, target)
      stableFrames = 0
    } else if (reachable) {
      stableFrames++
    }
    if (stableFrames >= 15 || performance.now() - start > timeout) return stop()
    frame = requestAnimationFrame(step)
  }

  for (const type of INTERRUPTS) window.addEventListener(type, stop, { passive: true })
  step()
  return stop
}
