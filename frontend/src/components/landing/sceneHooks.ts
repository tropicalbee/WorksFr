import { useLayoutEffect, useSyncExternalStore } from 'react'
import type { RefObject } from 'react'

export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    notify => {
      const list = window.matchMedia?.(query)
      list?.addEventListener?.('change', notify)
      return () => list?.removeEventListener?.('change', notify)
    },
    () => window.matchMedia?.(query).matches ?? false,
    () => false,
  )
}

export const useReducedMotion = () => useMediaQuery('(prefers-reduced-motion: reduce)')

// Scales a fixed-size canvas (.lp-sc-canvas, .lp-mini or .lp-end) to the width of its screen rectangle.
export function useScreenFit(screen: RefObject<HTMLElement | null>, canvasSelector: string, redo: unknown) {
  useLayoutEffect(() => {
    const el = screen.current
    if (!el) return
    const fit = () => {
      const canvas = el.querySelector<HTMLElement>(canvasSelector)
      if (canvas?.offsetWidth && el.clientWidth) el.style.setProperty('--sc-k', String(el.clientWidth / canvas.offsetWidth))
    }
    fit()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(fit)
    observer.observe(el)
    return () => observer.disconnect()
  }, [screen, canvasSelector, redo])
}

const LIVE_QUERY = '(min-width: 761px) and (prefers-reduced-motion: no-preference)'

// The scroll scene plays only on wide screens, with motion allowed, in a browser that has scroll timelines.
export function useStoryLive(): boolean {
  const wide = useMediaQuery(LIVE_QUERY)
  return wide && typeof CSS !== 'undefined' && CSS.supports?.('animation-timeline: view()') === true
}

// The height of the part of the header that stays stuck at the top while scrolling.
function stickyHeaderHeight(): number {
  const header = document.querySelector<HTMLElement>('header')
  if (!header) return 0
  const sticky = [header, ...Array.from(header.querySelectorAll<HTMLElement>('*'))].find(el => getComputedStyle(el).position === 'sticky')
  return (sticky ?? header).offsetHeight
}

// Sets the scene's measured custom properties on resize only; the scroll itself is pure CSS.
export function useStoryFit(track: RefObject<HTMLElement | null>, live: boolean) {
  useLayoutEffect(() => {
    const el = track.current
    if (!el || !live) return
    const fit = () => {
      const hdr = stickyHeaderHeight()
      const vw = document.documentElement.clientWidth
      const vh = window.innerHeight
      // whole pixels: a frame at a half-pixel offset renders the small monitor text soft on some GPUs
      const fw = 2 * Math.floor(Math.min(vw, 1920, (vh - hdr) * 1672 / 941) / 2)
      const fh = Math.round(fw * 941 / 1672)
      const x0 = Math.round((vw - fw) / 2)
      const top = hdr + Math.round((vh - hdr - fh) / 2)
      // the screen's content column lines up with the 1240px page column
      const k = Math.min(vw / 940, (vh - hdr) / 518, 1240 / 844)
      const set = (name: string, value: string) => el.style.setProperty(name, value)
      set('--hdr', `${hdr}px`)
      set('--fw', `${fw}px`)
      set('--fh', `${fh}px`)
      set('--fx', `${x0}px`)
      set('--fy', `${top}px`)
      // the hero monitor's screen rectangle (.lp-hs-stage-d .lp-hs-screen), for the still copy laid over it
      set('--sx', `${x0 + Math.round(0.34151 * fw)}px`)
      set('--sy', `${top + Math.round(0.31031 * fh)}px`)
      set('--sw', `${Math.round(0.31699 * fw)}px`)
      set('--sh', `${Math.round(0.31031 * fh)}px`)
      set('--k', String(k))
      set('--s-a', String((940 * k) / (0.31699 * fw)))
      set('--dy-a', `${0.03454 * fh}px`)
      set('--s-n', String((940 * k) / (0.35347 * fw)))
      set('--dy-n', `${0.01806 * fh}px`)
      set('--dy-n2', '0px')
      // where the sharp end screen lands: the night monitor's screen rectangle once the photo has been pulled back
      const pull = 1.22
      const ox = x0 + 0.5003 * fw, oy = top + 0.48194 * fh
      const cx = x0 + (0.32356 + 0.35347 / 2) * fw, cy = top + (0.30925 + 0.34538 / 2) * fh
      set('--e-dx', `${ox + pull * (cx - ox) - vw / 2}px`)
      set('--e-dy', `${oy + pull * (cy - oy) - (hdr + (vh - hdr) / 2)}px`)
      set('--e-s', String(0.35347 * fw * pull / 940))
    }
    fit()
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  }, [track, live])
}
