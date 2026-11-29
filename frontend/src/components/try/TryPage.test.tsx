// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import TryPage from '@/pages/TryPage'

const { flags } = vi.hoisted(() => ({ flags: { showcase: false } }))
vi.mock('@/api/checkSource', () => ({ get isShowcase() { return flags.showcase } }))
vi.mock('@/components/SiteHeader', () => ({ SiteHeader: () => null }))
vi.mock('@/components/landing/LandingFooter', () => ({ LandingFooter: () => null }))

let root: ReturnType<typeof createRoot> | undefined

afterEach(() => {
  act(() => root?.unmount())
  flags.showcase = false
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function renderPage(phone = false) {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: phone })))
  vi.stubGlobal('navigator', { userAgent: 'Windows' })
  const host = document.createElement('div')
  document.body.append(host)
  root = createRoot(host)
  act(() => root?.render(<MemoryRouter><TryPage /></MemoryRouter>))
  return host
}

it('renders the approved section order, setup steps, and backend troubleshooting messages', () => {
  const host = renderPage()
  const headings = [...host.querySelectorAll('main h1, main h2, #using h3')].map(node => node.textContent)
  expect(headings).toEqual([
    'Try WorksFr', 'Run WorksFr yourself', 'If setup fails', "Why isn't there a live demo?",
    'Use a bookmarklet', 'Using it', 'Troubleshooting',
  ])
  expect([...host.querySelectorAll('#steps article')].map(node => node.id)).toEqual(
    ['s1', 's2', 's3', 's4', 's5', 's6'],
  )
  expect(host.querySelector('#steps')?.nextElementSibling?.textContent).toContain('If setup fails')
  for (const text of [
    'WorksFr needs Docker to run the code. Start Docker Desktop and try again.',
    "The sandbox image isn't built yet. Run: docker build -t worksfr-sandbox sandbox/",
    'Repairs are paused because every AI provider is unavailable or rate limited. The check still labels steps.',
  ]) expect([...host.querySelectorAll('#steps-help b')].map(node => node.textContent)).toContain(text)
})

it('tracks the active sidebar entry and keeps a clicked entry current until user scrolling', () => {
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => { callback(0); return 1 })
  const host = renderPage()
  const nav = host.querySelector('nav[aria-label="On this page"]')!
  const entries = [...nav.querySelectorAll<HTMLAnchorElement>('li a')]
  expect(entries.map(anchor => anchor.hash)).toEqual(['#steps', '#why', '#setup', '#using'])
  expect([...nav.querySelectorAll('[role="group"] > a')].map(anchor => anchor.getAttribute('href')))
    .toEqual(['#run', '#bm'])
  vi.spyOn(document.documentElement, 'scrollHeight', 'get').mockReturnValue(10000)
  const current = () => [...nav.querySelectorAll('[aria-current="location"]')].map(a => a.getAttribute('href'))
  for (const [index, anchor] of entries.entries()) {
    const section = host.querySelector(anchor.hash)!
    vi.spyOn(section, 'getBoundingClientRect').mockReturnValue({ top: 50 + 80 * index } as DOMRect)
  }
  act(() => window.dispatchEvent(new Event('scroll')))
  expect(current()).toEqual(['#why'])
  act(() => entries[3].click())
  act(() => window.dispatchEvent(new Event('scroll')))
  expect(current()).toEqual(['#using'])
  act(() => window.dispatchEvent(new Event('wheel')))
  expect(current()).toEqual(['#why'])
})

it('marks the last sidebar entry active at the bottom of the page, and a click lock still holds there', () => {
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => { callback(0); return 1 })
  const host = renderPage()
  const nav = host.querySelector('nav[aria-label="On this page"]')!
  const entries = [...nav.querySelectorAll<HTMLAnchorElement>('li a')]
  const current = () => [...nav.querySelectorAll('[aria-current="location"]')].map(a => a.getAttribute('href'))
  for (const [index, anchor] of entries.entries()) {
    vi.spyOn(host.querySelector(anchor.hash)!, 'getBoundingClientRect').mockReturnValue({ top: 50 + 80 * index } as DOMRect)
  }
  const scrollTo = (y: number, height: number) => {
    vi.spyOn(document.documentElement, 'scrollHeight', 'get').mockReturnValue(height)
    vi.stubGlobal('innerHeight', 800)
    vi.stubGlobal('scrollY', y)
    act(() => window.dispatchEvent(new Event('scroll')))
  }
  scrollTo(100, 10000)
  expect(current()).toEqual(['#why'])
  scrollTo(9200, 10000)
  expect(current()).toEqual(['#using'])
  // A page too short to scroll is not "at the bottom".
  scrollTo(0, 700)
  expect(current()).toEqual(['#why'])
  scrollTo(9200, 10000)
  act(() => entries[0].click())
  scrollTo(9200, 10000)
  expect(current()).toEqual(['#steps'])
  act(() => window.dispatchEvent(new Event('wheel')))
  expect(current()).toEqual(['#using'])
})

function toggle(host: HTMLElement) {
  return host.querySelector<HTMLButtonElement>('button[aria-controls="try-nav"]')!
}

function memoryStorage() {
  const data = new Map<string, string>()
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => { data.set(key, value) },
  }
}

it('collapses and restores the sidebar with an accessible toggle, and remembers the choice', () => {
  vi.stubGlobal('localStorage', memoryStorage())
  const host = renderPage()
  const button = toggle(host)
  const nav = host.querySelector<HTMLElement>('#try-nav')!
  expect(nav.getAttribute('aria-label')).toBe('On this page')
  expect(button.getAttribute('aria-expanded')).toBe('true')
  expect(nav.hidden).toBe(false)
  expect(host.querySelector('.try-docs-collapsed')).toBeNull()
  act(() => button.click())
  expect(button.getAttribute('aria-expanded')).toBe('false')
  expect(nav.hidden).toBe(true)
  expect(host.querySelector('.try-docs-collapsed')).not.toBeNull()
  expect(button.getAttribute('aria-label')).toBe('Show page navigation')
  act(() => root?.unmount())
  const again = renderPage()
  expect(toggle(again).getAttribute('aria-expanded')).toBe('false')
  act(() => toggle(again).click())
  expect(toggle(again).getAttribute('aria-expanded')).toBe('true')
  expect(again.querySelector<HTMLElement>('#try-nav')?.hidden).toBe(false)
})

it('still toggles the sidebar when localStorage throws', () => {
  const broken = {
    getItem() { throw new Error('blocked') },
    setItem() { throw new Error('blocked') },
  }
  vi.stubGlobal('localStorage', broken)
  const host = renderPage()
  expect(toggle(host).getAttribute('aria-expanded')).toBe('true')
  act(() => toggle(host).click())
  expect(toggle(host).getAttribute('aria-expanded')).toBe('false')
  expect(host.querySelector<HTMLElement>('#try-nav')?.hidden).toBe(true)
})

it('wraps the toggle and nav in the .try-rail column that the 900px media query hides', () => {
  const host = renderPage()
  const rail = host.querySelector('.docs > .try-rail')
  expect(rail?.contains(toggle(host))).toBe(true)
  expect(rail?.contains(host.querySelector('#try-nav'))).toBe(true)
})

it.each([true, false])('renders jump anchors and sets the details default with phone media match %s', phone => {
  const host = renderPage(phone)
  expect([...host.querySelectorAll('nav[aria-label="Jump to"] a')].map(a => a.getAttribute('href')))
    .toEqual(['#run', '#bm'])
  expect(host.querySelector<HTMLDetailsElement>('#copy-link')?.open).toBe(phone)
})

it('only renders the selected system commands', () => {
  const host = renderPage()
  const labels = () => [...host.querySelectorAll('#s4 code[tabindex]')].map(c => c.textContent)
  expect(labels()).toContain(String.raw`.venv\Scripts\Activate.ps1`)
  expect(labels()).toContain('Copy-Item .env.example .env')
  expect(labels()).not.toContain('source .venv/bin/activate')
  const other = [...host.querySelectorAll('button')].find(b => b.textContent === 'macOS or Linux')
  act(() => other?.click())
  expect(other?.getAttribute('aria-pressed')).toBe('true')
  expect(labels()).toContain('source .venv/bin/activate')
  expect(labels()).toContain('cp .env.example .env')
  expect(labels()).not.toContain('Copy-Item .env.example .env')
})

function commandButton(host: HTMLElement, command: string) {
  const line = [...host.querySelectorAll('.cmd')].find(node => node.querySelector('code')?.textContent === command)
  return line?.querySelector<HTMLButtonElement>('button') ?? null
}

it.each([
  [true, 'Copied'],
  [false, 'Could not copy. Select the text and copy it manually.'],
])('reports command clipboard results within the card, success %s', async (success, status) => {
  const host = renderPage()
  const writeText = vi.fn()
  if (success) writeText.mockResolvedValue(undefined)
  else writeText.mockRejectedValue(new Error('Denied'))
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  const command = 'docker build -t worksfr-sandbox sandbox/'
  const button = commandButton(host, command)
  await act(async () => button?.click())
  expect(writeText).toHaveBeenCalledWith(command)
  expect(host.querySelector('#s3 [aria-live="polite"]')?.textContent).toBe(status)
})

it('shows the full bookmarklet setup in showcase mode, pointing at the local WorksFr', () => {
  flags.showcase = true
  const host = renderPage()
  const nav = host.querySelector('nav[aria-label="On this page"]')
  for (const hash of ['#bm', '#setup', '#using']) expect(nav?.querySelector(`a[href="${hash}"]`)).toBeTruthy()
  expect(host.querySelector('#setup')).not.toBeNull()
  expect(host.querySelector('#setup a.bm')?.getAttribute('href')).toContain('http://localhost:5173/send')
})

it.each([
  [false, 'Windows PowerShell', 'PS>', 'Terminal'],
  [true, 'Terminal', '$', 'Windows PowerShell'],
])('terminal titles and prompts follow the system switch (unix %s)', (unix, title, prompt, other) => {
  const host = renderPage()
  if (unix) act(() => [...host.querySelectorAll('button')].find(b => b.textContent === 'macOS or Linux')?.click())
  for (const step of ['s2', 's3', 's4', 's5']) {
    const root = host.querySelector(`#${step}`)!
    expect(root.querySelector('.terminal-title')?.textContent).toBe(title)
    expect(root.querySelector('.terminal-title')?.textContent).not.toBe(other)
    const prompts = [...root.querySelectorAll('.terminal-prompt')].map(node => node.textContent)
    expect(prompts.length).toBeGreaterThan(0)
    expect(new Set(prompts)).toEqual(new Set([prompt]))
  }
  expect(host.querySelector('#s1 .url-path')?.textContent).toBe('Checklist')
  expect(host.querySelector('#s6 .url-path')?.textContent).toBe('localhost:5173')
})

it('shows the success lines inside the terminal after the last command', () => {
  const host = renderPage()
  expect(host.querySelector('#s4 .terminal-lines')?.lastElementChild?.textContent)
    .toBe('The terminal ends with Application startup complete.')
  expect(host.querySelector('#s5 .terminal-lines')?.lastElementChild?.textContent)
    .toBe('Vite prints Local: http://localhost:5173/')
  expect([...host.querySelectorAll('#s6 .signal span')].map(node => node.textContent))
    .toEqual(['You will see', 'each step labeled from a real sandbox run'])
})

describe('icon copy button', () => {
  const command = 'docker build -t worksfr-sandbox sandbox/'

  it('has an accessible label, a tooltip and no visible text', () => {
    const button = commandButton(renderPage(), command)!
    expect(button.getAttribute('aria-label')).toBe('Copy command')
    expect(button.title).toBe('Copy command')
    expect(button.textContent).toBe('')
    expect(button.querySelector('.lucide-copy')).not.toBeNull()
    expect(button.hasAttribute('data-copied')).toBe(false)
  })

  it('swaps to the check icon for 1.5s after a successful copy, then back', async () => {
    vi.useFakeTimers()
    try {
      const host = renderPage()
      vi.stubGlobal('navigator', { clipboard: { writeText: vi.fn().mockResolvedValue(undefined) } })
      const button = commandButton(host, command)!
      await act(async () => button.click())
      expect(button.hasAttribute('data-copied')).toBe(true)
      expect(button.querySelector('.lucide-check')).not.toBeNull()
      expect(button.querySelector('.lucide-copy')).toBeNull()
      act(() => { vi.advanceTimersByTime(1499) })
      expect(button.hasAttribute('data-copied')).toBe(true)
      act(() => { vi.advanceTimersByTime(2) })
      expect(button.hasAttribute('data-copied')).toBe(false)
      expect(button.querySelector('.lucide-copy')).not.toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('keeps the copy icon and shows the failure status when the clipboard is denied', async () => {
    const host = renderPage()
    vi.stubGlobal('navigator', { clipboard: { writeText: vi.fn().mockRejectedValue(new Error('Denied')) } })
    const button = commandButton(host, command)!
    await act(async () => button.click())
    expect(button.hasAttribute('data-copied')).toBe(false)
    expect(button.querySelector('.lucide-copy')).not.toBeNull()
    expect(host.querySelector('#s3 [aria-live="polite"]')?.textContent)
      .toBe('Could not copy. Select the text and copy it manually.')
  })
})
