// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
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
    'Try WorksFr', 'Run WorksFr yourself', "Why isn't there a live demo?",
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
  const rail = host.querySelector('.try-docs > .try-rail')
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
  const labels = () => [...host.querySelectorAll('#s4 button')].map(b => b.getAttribute('aria-label'))
  expect(labels()).toContain(String.raw`Copy: .venv\Scripts\Activate.ps1`)
  expect(labels()).toContain('Copy: Copy-Item .env.example .env')
  expect(labels()).not.toContain('Copy: source .venv/bin/activate')
  const other = [...host.querySelectorAll('button')].find(b => b.textContent === 'macOS or Linux')
  act(() => other?.click())
  expect(other?.getAttribute('aria-pressed')).toBe('true')
  expect(labels()).toContain('Copy: source .venv/bin/activate')
  expect(labels()).toContain('Copy: cp .env.example .env')
  expect(labels()).not.toContain('Copy: Copy-Item .env.example .env')
})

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
  const button = host.querySelector<HTMLButtonElement>(`button[aria-label="Copy: ${command}"]`)
  await act(async () => button?.click())
  expect(writeText).toHaveBeenCalledWith(command)
  expect(host.querySelector('#s3 [aria-live="polite"]')?.textContent).toBe(status)
})

it('keeps the showcase group link and drops links to unavailable sections', () => {
  flags.showcase = true
  const host = renderPage()
  const nav = host.querySelector('nav[aria-label="On this page"]')
  expect(nav?.querySelector('a[href="#bm"]')).toBeTruthy()
  expect(nav?.querySelector('a[href="#setup"], a[href="#using"]')).toBeNull()
  expect(host.querySelector('#bm')?.textContent).toContain('local WorksFr installation')
})
