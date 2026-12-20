// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchCheckReport } from '@/api/checkSource'
import type { CheckReport } from '@/api/types'
import { checkCache } from '@/lib/checkCache'
import bench from '../../../public/showcase/bench.json'
import { clearBenchCache } from './bench'
import caseStudies from '../../../public/showcase/case-studies.json'
import snippetReport from '../../../public/showcase/checks/36857b3f28a746de8b64493e2a715ea3.json'
import { clearSnippetCache } from './snippetExample'
import { END_CHECK_ID, HERO_CHECK_ID, SNIPPET_CHECK_ID } from './sceneIds'
import { ShowcaseStory } from './ShowcaseStory'

vi.mock('@/api/checkSource', () => ({ fetchCheckReport: vi.fn(), openCheckEvents: vi.fn(() => null) }))

const heroReport = {
  id: HERO_CHECK_ID, status: 'done', source: 'https://example.test/guide', source_kind: 'url',
  date_source: 'unknown', created_at: '2026-01-01T00:00:00Z', title: 'A pandas guide',
  versions: { pandas: '3.1.1' },
  steps: [{
    idx: 51, kind: 'python', label: 'broken', verdict: 'fixed',
    original_code: "df.groupby('Organization').mean()",
    final_code: "df.groupby('Organization')['Sales'].mean()",
    reason: "TypeError: dtype 'str' does not support operation 'mean'",
    explanation: 'Pandas now refuses to average text.',
    apis_changed: ['pandas.DataFrame.groupby'],
    repair_attempts: [{
      attempt: 1, patched_code: '', explanation: '', verdict: 'fixed',
      result: { id: 'r', status: 'ok', stdout: '', stderr: '', result: 'A 1.5', warnings: [], error: null, duration_ms: 5 },
    }],
  }],
} as unknown as CheckReport

const endReport = {
  id: END_CHECK_ID, status: 'done', source: 'https://www.example.test/python/append/', source_kind: 'url',
  date_source: 'page', created_at: '2026-01-01T00:00:00Z', title: 'Append data to a DataFrame',
  score: { works: 1, deprecated: 0, broken: 5, cant_verify: 2, fixed: 5, fixed_unverified: 0, still_run: 6, checked: 8, ratio: 0.75 },
  steps: [],
} as unknown as CheckReport

let root: ReturnType<typeof createRoot> | undefined

type Browser = { wide?: boolean; reduced?: boolean; timelines?: boolean; phone?: boolean }

function stubBrowser({ wide = true, reduced = false, timelines = true, phone = false }: Browser = {}) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('prefers-reduced-motion: reduce') ? reduced
      : query.includes('761px') ? wide && !reduced
        : query.includes('760px') ? phone : false,
    addEventListener() {}, removeEventListener() {},
  }))
  vi.stubGlobal('CSS', { supports: () => timelines })
}

async function mount() {
  const host = document.createElement('div')
  const current = createRoot(host)
  root = current
  await act(async () => current.render(<MemoryRouter><ShowcaseStory /></MemoryRouter>))
  return host
}

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.mocked(fetchCheckReport).mockReset().mockImplementation(id =>
    Promise.resolve(new Response(JSON.stringify(id === HERO_CHECK_ID ? heroReport : id === SNIPPET_CHECK_ID ? snippetReport : endReport))))
  vi.stubGlobal('fetch', vi.fn((url: string) =>
    Promise.resolve(new Response(JSON.stringify(url.includes('case-studies') ? caseStudies : bench)))))
  clearBenchCache()
  clearSnippetCache()
  checkCache.finished.clear()
  stubBrowser()
})

afterEach(() => {
  act(() => root?.unmount())
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const headings = (host: HTMLElement) => Array.from(host.querySelectorAll('h2')).map(h => h.textContent)

it('plays the scroll scene on a wide screen with motion and scroll timelines', async () => {
  vi.useFakeTimers()
  const host = await mount()
  const story = host.querySelector('section.lp-story') as HTMLElement
  expect(story.classList.contains('lp-story-live')).toBe(true)
  expect(story.style.getPropertyValue('--fw')).not.toBe('')
  expect(story.style.getPropertyValue('--hdr')).not.toBe('')
  expect(story.querySelector('.lp-scr-end .lp-end-h')?.textContent).toBe('Append data to a DataFrame')
  await act(async () => { vi.advanceTimersByTime(3000) })
  expect(host.querySelector('.lp-hs .lp-sc')?.getAttribute('data-beat')).toBe('1')
})

it.each([
  ['reduced motion', { reduced: true }],
  ['no scroll timelines', { timelines: false }],
])('shows the still composition with %s', async (_name, options) => {
  stubBrowser(options)
  const host = await mount()
  const story = host.querySelector('section.lp-story') as HTMLElement
  expect(story.classList.contains('lp-story-live')).toBe(false)
  expect(story.querySelector('.lp-scr-end')).toBeNull()
  expect(story.querySelector('.lp-fix .lp-sc')?.getAttribute('data-beat')).toBe('3')
  expect(story.querySelector('.lp-cmp .lp-cv')).not.toBeNull()
  expect(story.style.getPropertyValue('--fw')).toBe('')
})

it('keeps the hero autoplay outside the live scene', async () => {
  stubBrowser({ timelines: false })
  vi.useFakeTimers()
  const host = await mount()
  const hero = host.querySelector('.lp-hs .lp-sc')!
  expect(hero.getAttribute('data-beat')).toBe('1')
  await act(async () => { vi.advanceTimersByTime(1800) })
  expect(hero.getAttribute('data-beat')).toBe('3')
})

it('has both headings in every mode', async () => {
  for (const options of [{}, { timelines: false }, { phone: true, wide: false }]) {
    stubBrowser(options)
    const host = await mount()
    expect(headings(host)).toEqual(['One line broke. One line fixed it.', 'A chatbot guesses. WorksFr checks.'])
    act(() => root?.unmount())
    clearBenchCache()
    clearSnippetCache()
  }
})

it('draws the comparison from bench.json', async () => {
  const host = await mount()
  const screen = host.querySelector('.lp-cmp')!
  expect(screen.querySelector('.lp-cfoot')?.textContent).toContain(`Share of ${bench.broken} broken steps whose replacement ran clean, from ${bench.tutorials} tutorials`)
  const bars = Array.from(screen.querySelectorAll<HTMLElement>('.lp-share'))
  expect(bars.map(bar => bar.querySelector('b')?.textContent)).toEqual(['68%', '81%'])
  expect(bars.map(bar => bar.style.getPropertyValue('--v'))).toEqual(['67.9%', '81.5%'])
  expect(screen.querySelector('.lp-bad .lp-cwho')?.textContent).toBe('An AI model, from memory4 of 20 snippets it wrote used removed APIs')
  expect(screen.querySelector('.lp-bad .lp-ccode')?.textContent).toBe('rmse = mean_squared_error(y_true, y_pred, squared=False)')
  expect(screen.querySelector('.lp-bad .lp-ccode b')?.textContent).toBe('squared=False')
  expect(screen.querySelector('.lp-good .lp-ccode')?.textContent).toBe('rmse = np.sqrt(mean_squared_error(y_true, y_pred))')
  expect(screen.querySelector('.lp-good .lp-ccode b')?.textContent).toBe('np.sqrt(')
  expect(screen.querySelector('.lp-bad .lp-cres')?.textContent).toBe("TypeError: got an unexpected keyword argument 'squared'")
  expect(screen.querySelector('.lp-good .lp-cres')?.textContent).toBe('Ran in the sandbox without an error.')
  expect(screen.querySelector('.lp-cbar')?.textContent).toContain('scikit-learn removed the squared argument')
  expect(screen.querySelector('.lp-cbar')?.textContent).toContain('AI-written code test')
})

it('stacks cards on a phone', async () => {
  stubBrowser({ phone: true, wide: false })
  const host = await mount()
  const story = host.querySelector('section.lp-story')!
  expect(story.classList.contains('lp-story-live')).toBe(false)
  expect(story.querySelector('.lp-panel')).toBeNull()
  const cards = Array.from(story.querySelectorAll('[data-slot="card"]'))
  expect(cards).toHaveLength(3)
  expect(cards[0].textContent).toContain('Step 52')
  expect(cards[0].querySelector('[data-slot="badge"]')?.textContent).toBe('pandas 3.1.1')
  expect(story.querySelector('.lp-mm-sec:last-child .lp-mm-lede')?.textContent)
    .toBe('An AI model wrote this from memory. scikit-learn no longer accepts it.')
  expect(cards[1].textContent).toContain('4 of 20 snippets it wrote used removed APIs')
  expect(cards[1].textContent).toContain("TypeError: got an unexpected keyword argument 'squared'")
  expect(cards[1].querySelector('[data-slot="badge"]')?.textContent).toBe('from memory')
  expect(cards[2].textContent).toContain('rmse = np.sqrt(mean_squared_error(y_true, y_pred))')
  expect(cards[2].querySelector('[data-slot="badge"]')?.textContent).toBe('runs every fix')
  expect(Array.from(story.querySelectorAll('.lp-share b')).map(b => b.textContent)).toEqual(['68%', '81%'])
})
