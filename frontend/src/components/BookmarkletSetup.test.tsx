// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import { BookmarkletSetup } from './BookmarkletSetup'

const origin = 'http://localhost:5173'
let root: ReturnType<typeof createRoot> | undefined

afterEach(() => {
  act(() => root?.unmount())
  vi.unstubAllGlobals()
})

function renderSetup(showcase = false) {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  document.body.append(host)
  root = createRoot(host)
  act(() => root?.render(<BookmarkletSetup showcase={showcase} origin={origin} />))
  return host
}

it('uses roving focus, automatic selection, and the active browser copy', () => {
  vi.stubGlobal('navigator', { userAgent: 'Chrome/123' })
  const host = renderSetup()
  const tabs = [...host.querySelectorAll<HTMLButtonElement>('[role="tab"]')]
  const panel = host.querySelector('[role="tabpanel"]')
  expect(tabs.map(tab => tab.textContent)).toEqual(['Chrome', 'Edge', 'Brave', 'Firefox'])
  expect(tabs.map(tab => tab.tabIndex)).toEqual([0, -1, -1, -1])
  function press(from: number, key: string, to: number) {
    act(() => tabs[from].dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })))
    expect(document.activeElement).toBe(tabs[to])
    expect(tabs.filter(tab => tab.tabIndex === 0)).toEqual([tabs[to]])
    expect(tabs[to].getAttribute('aria-selected')).toBe('true')
    expect(tabs[to].getAttribute('aria-controls')).toBe(panel?.id)
    expect(panel?.getAttribute('aria-labelledby')).toBe(tabs[to].id)
  }
  press(0, 'ArrowRight', 1)
  expect(panel?.textContent).toContain('favorites bar')
  expect(panel?.textContent).toContain('Add favorite')
  press(1, 'Home', 0)
  press(0, 'ArrowLeft', 3)
  expect(panel?.textContent).toContain('bookmarks toolbar')
  expect(panel?.textContent).toContain('location')
  press(3, 'Home', 0)
  press(0, 'End', 3)
})

it.each([
  ['Chrome/123', false, 'Chrome'],
  ['Chrome/123 Edg/123', false, 'Edge'],
  ['Firefox/123', false, 'Firefox'],
  ['Chrome/123', true, 'Brave'],
])('preselects browser for user agent %s and Brave flag %s', (userAgent, brave, browser) => {
  vi.stubGlobal('navigator', { userAgent, brave: brave ? {} : undefined })
  expect(renderSetup().querySelector('[role="tab"][aria-selected="true"]')?.textContent).toBe(browser)
})

it.each([
  [true, 'Copied'],
  [false, 'Could not copy the link. Try dragging it to your bookmarks bar.'],
])('reports the clipboard result when copying succeeds: %s', async (succeeds, status) => {
  const host = renderSetup()
  const writeText = vi.fn()
  if (succeeds) {
    writeText.mockResolvedValue(undefined)
  } else {
    writeText.mockRejectedValue(new Error('Clipboard denied'))
  }
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  const copy = [...host.querySelectorAll('button')].find(button => button.textContent === 'Copy link')
  await act(async () => copy?.click())

  expect(writeText).toHaveBeenCalledWith(host.querySelector('a')?.getAttribute('href'))
  expect(host.querySelector('[aria-live="polite"]')?.textContent).toBe(status)
})

it('renders a draggable bookmarklet link', () => {
  const anchor = renderSetup().querySelector('a')
  expect(anchor?.draggable).toBe(true)
  expect(anchor?.textContent).toBe('Send to WorksFr')
  expect(anchor?.getAttribute('href')).toMatch(/^javascript:/)
})

it('only shows local setup guidance in showcase mode', () => {
  const host = renderSetup(true)
  expect(host.textContent).toContain('local WorksFr installation')
  expect(host.querySelector('a, button')).toBeNull()
})
