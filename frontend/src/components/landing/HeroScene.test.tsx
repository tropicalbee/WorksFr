// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchCheckReport } from '@/api/checkSource'
import type { CheckReport } from '@/api/types'
import { checkCache } from '@/lib/checkCache'
import { HeroScene } from './HeroScene'
import { HERO_CHECK_ID } from './sceneIds'

vi.mock('@/api/checkSource', () => ({ fetchCheckReport: vi.fn(), openCheckEvents: vi.fn(() => null) }))

const report = {
  id: HERO_CHECK_ID, status: 'done', source: 'https://example.test/guide', source_kind: 'url',
  date_source: 'unknown', created_at: '2026-01-01T00:00:00Z', title: 'A pandas guide',
  versions: { pandas: '3.1.1' },
  steps: [{
    idx: 51, kind: 'python', label: 'broken', verdict: 'fixed',
    original_code: "df.groupby('A').mean()\n\n# note\n\ndf.groupby('A').sum()",
    final_code: "df.groupby('A')['B'].mean()\n\n# note\n\ndf.groupby('A')['B'].sum()",
    reason: "TypeError: dtype 'str' does not support operation 'mean'",
    explanation: 'Pandas now refuses to average text. Pick the number column first.',
    apis_changed: ['pandas.DataFrame.groupby'],
    repair_attempts: [{
      attempt: 1, patched_code: '', explanation: '', verdict: 'fixed',
      result: { id: 'r', status: 'ok', stdout: '', stderr: '', result: 'A 1.5\nB 2.5', warnings: [], error: null, duration_ms: 5 },
    }],
  }],
} as unknown as CheckReport

let root: ReturnType<typeof createRoot> | undefined

function stubMedia(matches: (query: string) => boolean) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: matches(query), addEventListener() {}, removeEventListener() {},
  }))
}

async function mount(rest = false) {
  const host = document.createElement('div')
  const current = createRoot(host)
  root = current
  await act(async () => current.render(<MemoryRouter><HeroScene rest={rest} /></MemoryRouter>))
  return host
}

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.mocked(fetchCheckReport).mockReset().mockImplementation(() => Promise.resolve(new Response(JSON.stringify(report))))
  checkCache.finished.clear()
  stubMedia(() => false)
})

afterEach(() => {
  act(() => root?.unmount())
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it('renders the headline, the photo and both links', async () => {
  const host = await mount()
  expect(host.querySelector('h1')?.textContent).toBe('Does this tutorial still run?')
  const links = Array.from(host.querySelectorAll('a')).map(a => [a.textContent?.trim(), a.getAttribute('href')])
  expect(links).toEqual([
    ['Watch one get fixed', `/checks/${HERO_CHECK_ID}#step-52`],
    ['Check your own', '/try'],
  ])
  const img = host.querySelector('img')!
  expect(img.getAttribute('src')).toBe('/scenes/hero-desk.webp')
  expect(img.getAttribute('alt')).toBe('')
  expect(img.getAttribute('fetchpriority')).toBe('high')
})

it('fills the screen from the saved step and plays the beats once', async () => {
  vi.useFakeTimers()
  const host = await mount()
  const screen = host.querySelector('.lp-sc')!
  expect(screen.textContent).toContain('Step 52')
  expect(screen.textContent).toContain("TypeError: dtype 'str' does not support operation 'mean'")
  expect(screen.textContent).toContain('Pandas now refuses to average text.')
  expect(screen.textContent).not.toContain('Pick the number column first.')
  expect(screen.textContent).toContain('pandas 3.1.1')
  expect(screen.querySelector('.lp-rp-out')?.textContent).toBe('A 1.5\nB 2.5')
  expect(screen.querySelectorAll('.lp-rp-rm')).toHaveLength(2)
  expect(screen.getAttribute('data-beat')).toBe('1')
  await act(async () => { vi.advanceTimersByTime(900) })
  expect(screen.getAttribute('data-beat')).toBe('2')
  await act(async () => { vi.advanceTimersByTime(900) })
  expect(screen.getAttribute('data-beat')).toBe('3')
})

it('shows the final beat at once for reduced motion', async () => {
  stubMedia(query => query.includes('prefers-reduced-motion'))
  const host = await mount()
  expect(host.querySelector('.lp-sc')?.getAttribute('data-beat')).toBe('3')
})

it('keeps the screen dark until the report loads', async () => {
  vi.mocked(fetchCheckReport).mockReturnValue(new Promise(() => {}))
  const host = await mount()
  expect(host.querySelector('.lp-hs-screen')).not.toBeNull()
  expect(host.querySelector('.lp-sc')).toBeNull()
})

it('uses the portrait photo and the compact screen on a phone', async () => {
  stubMedia(query => query.includes('760px'))
  const host = await mount()
  expect(host.querySelector('img')?.getAttribute('src')).toBe('/scenes/hero-desk-phone.webp')
  expect(host.querySelector('.lp-mini')?.textContent).toContain('Ran in the sandbox without an error.')
  expect(host.querySelector('.lp-sc-canvas')).toBeNull()
})

it('rests on the broken step when the scroll scene plays the fix', async () => {
  vi.useFakeTimers()
  const host = await mount(true)
  const screen = host.querySelector('.lp-sc')!
  await act(async () => { vi.advanceTimersByTime(3000) })
  expect(screen.getAttribute('data-beat')).toBe('1')
})
