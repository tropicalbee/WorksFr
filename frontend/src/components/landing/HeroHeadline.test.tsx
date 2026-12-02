// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import { HeroHeadline } from './HeroHeadline'
let root: ReturnType<typeof createRoot>

afterEach(() => {
  act(() => root?.unmount())
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function visibleText(host: HTMLElement) {
  const typed = host.querySelector('.lp-hl-typed')!
  return Array.from(typed.childNodes).filter(node => node.nodeType === Node.TEXT_NODE).map(node => node.textContent).join('')
}

it('shows the first sentence immediately and stops after one cycle', () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} })
  vi.useFakeTimers()
  const host = document.createElement('div')
  root = createRoot(host)
  act(() => root.render(<HeroHeadline lead="Check" tails={['the first', 'the second']} />))
  expect(visibleText(host)).toBe('Check the first')
  const sizers = Array.from(host.querySelectorAll('.lp-hl-size')).map(node => node.textContent)
  expect(sizers).toEqual(['Check the first', 'Check the second'])
  act(() => vi.advanceTimersByTime(30000))
  expect(visibleText(host)).toBe('Check the second')
  expect(host.querySelector('.lp-caret')).toBeNull()
})

it('shows the first sentence without animation for reduced motion', () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  const host = document.createElement('div')
  root = createRoot(host)
  act(() => root.render(<HeroHeadline lead="Check" tails={['the first', 'the second']} />))
  expect(visibleText(host)).toBe('Check the first')
  expect(host.querySelector('.lp-caret')).toBeNull()
})
