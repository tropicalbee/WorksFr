// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchCheckReport } from '@/api/checkSource'
import type { CheckReport } from '@/api/types'
import { checkCache } from '@/lib/checkCache'
import { EndFrame, EndReport, EndScene } from './EndScene'
import { END_CHECK_ID } from './sceneIds'

vi.mock('@/api/checkSource', () => ({ fetchCheckReport: vi.fn(), openCheckEvents: vi.fn(() => null) }))

const report = {
  id: END_CHECK_ID, status: 'done', source: 'https://www.example.test/python/append/', source_kind: 'url',
  date_source: 'page', created_at: '2026-01-01T00:00:00Z', title: 'Append data to a DataFrame',
  published: '2020-08-12',
  score: { works: 1, deprecated: 0, broken: 5, cant_verify: 2, fixed: 5, fixed_unverified: 0, still_run: 6, checked: 8, ratio: 0.75 },
  steps: [],
} as unknown as CheckReport

let root: ReturnType<typeof createRoot> | undefined

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.mocked(fetchCheckReport).mockReset().mockImplementation(() => Promise.resolve(new Response(JSON.stringify(report))))
  checkCache.finished.clear()
})

afterEach(() => {
  act(() => root?.unmount())
  vi.unstubAllGlobals()
})

async function mount(element = <EndScene />) {
  const host = document.createElement('div')
  const current = createRoot(host)
  root = current
  await act(async () => current.render(<MemoryRouter>{element}</MemoryRouter>))
  return host
}

it('renders the call to action without a photo', async () => {
  const host = await mount()
  expect(host.querySelector('h2')?.textContent).toBe('Your tutorial is next.')
  const links = Array.from(host.querySelectorAll('a')).map(a => [a.textContent?.trim(), a.getAttribute('href')])
  expect(links).toEqual([
    ['Run it on your machine', '/try'],
    ['Or open this report', `/checks/${END_CHECK_ID}`],
  ])
  expect(host.querySelector('input')).toBeNull()
  expect(host.querySelector('img')).toBeNull()
})

it('computes the screen text from the report', async () => {
  const host = await mount(<EndFrame report={report} />)
  expect(host.querySelector('img')?.getAttribute('src')).toBe('/scenes/end-desk.webp')
  const screen = host.querySelector('.lp-end')!
  expect(screen.querySelector('.lp-end-h')?.textContent).toBe('Append data to a DataFrame')
  expect(screen.querySelector('.lp-end-u')?.textContent).toBe('example.test · Published August 12, 2020')
  expect(screen.querySelector('.lp-end-s')?.textContent).toBe('6 of 8 checkable steps still run')
  const counts = Array.from(screen.querySelectorAll('li')).map(li => li.textContent)
  expect(counts).toEqual(['1 Works', '0 Deprecated', '5 Broken5 replacements ran', "2 Can't verify"])
})

it('shows an empty monitor until the report is there', async () => {
  const host = await mount(<EndFrame report={null} />)
  expect(host.querySelector('.lp-hs-screen')).not.toBeNull()
  expect(host.querySelector('.lp-end')).toBeNull()
})

it('renders the same screen on its own for the panel', async () => {
  const host = await mount(<EndReport report={report} />)
  expect(host.querySelector('.lp-end-h')?.textContent).toBe('Append data to a DataFrame')
})
