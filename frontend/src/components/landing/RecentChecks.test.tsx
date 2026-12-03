// @vitest-environment jsdom

import { act } from 'react'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { loadRecentChecks, type RecentCheck } from '@/api/checkSource'
import { checkCache } from '@/lib/checkCache'
import { RecentChecks } from './RecentChecks'

vi.mock('@/api/checkSource', () => ({ loadRecentChecks: vi.fn() }))

const check: RecentCheck = {
  id: 'example', title: 'Saved tutorial', source: 'https://example.test/tutorial',
  source_kind: 'url', date_source: 'unknown', status: 'done', created_at: '2026-01-01T00:00:00Z',
}
const load = vi.mocked(loadRecentChecks)
let root: ReturnType<typeof createRoot> | undefined

function mount() {
  const host = document.createElement('div')
  root = createRoot(host)
  const current = root
  act(() => flushSync(() => current.render(<MemoryRouter><RecentChecks /></MemoryRouter>)))
  return host
}

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.useFakeTimers()
  load.mockReset()
  checkCache.recent = null
})

afterEach(() => {
  act(() => root?.unmount())
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it('waits 300 ms for the accessible table skeleton', async () => {
  let finish!: (checks: RecentCheck[]) => void
  load.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  const host = mount()
  act(() => vi.advanceTimersByTime(299))
  expect(host.querySelector('[data-slot="skeleton"]')).toBeNull()
  act(() => vi.advanceTimersByTime(1))
  const loading = host.querySelector('[aria-busy="true"]')
  expect(loading?.querySelector('.sr-only')?.textContent).toBe('Loading')
  expect(loading?.querySelector('table')?.getAttribute('aria-hidden')).toBe('true')
  expect(loading?.querySelector('tbody tr')?.children).toHaveLength(6)
  await act(async () => finish([check]))
  expect(host.querySelector('[data-slot="skeleton"]')).toBeNull()
  expect(host.textContent).toContain('Saved tutorial')
})

it('shows cached rows immediately, refreshes them, and keeps them if a later refresh fails', async () => {
  const second = { ...check, title: 'Updated tutorial' }
  let refresh!: (checks: RecentCheck[]) => void
  load.mockResolvedValueOnce([check])
    .mockReturnValueOnce(new Promise(resolve => { refresh = resolve }))
    .mockRejectedValueOnce(new Error('offline'))
  const first = mount()
  await act(async () => {})
  act(() => vi.advanceTimersByTime(300))
  expect(first.querySelector('[data-slot="skeleton"]')).toBeNull()
  act(() => root?.unmount())

  const revisited = mount()
  expect(revisited.textContent).toContain('Saved tutorial')
  act(() => vi.advanceTimersByTime(300))
  expect(revisited.querySelector('[data-slot="skeleton"]')).toBeNull()
  await act(async () => refresh([second]))
  expect(revisited.textContent).toContain('Updated tutorial')
  act(() => root?.unmount())

  const offline = mount()
  await act(async () => {})
  expect(offline.textContent).toContain('Updated tutorial')
  expect(offline.textContent).not.toContain('could not be loaded')
  expect(load).toHaveBeenCalledTimes(3)
})

it('retries a failed load using the same loader', async () => {
  load.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([check])
  const host = mount()
  await act(async () => {})
  const retry = Array.from(host.querySelectorAll('button')).find(button => button.textContent === 'Retry')
  expect(retry).toBeDefined()
  await act(async () => retry?.click())
  expect(load).toHaveBeenCalledTimes(2)
  expect(host.textContent).toContain('Saved tutorial')
})

it.each([1, 2])('explains %i partial fixes separately from unchecked steps', async count => {
  load.mockResolvedValueOnce([{ ...check, score: {
    works: 0, deprecated: 0, broken: count, fixed: 0, fixed_unverified: count,
    cant_verify: 0, still_run: 0, checked: count, ratio: 0, output_compared: 0, output_differs: 0,
  } }])
  const host = mount()
  await act(async () => {})
  const note = host.querySelector('.lp-result-note')
  expect(note?.textContent).toBe(`+${count} partial ${count === 1 ? 'fix' : 'fixes'}`)
  expect(note?.getAttribute('title')).toBe('Ran past the broken line, then stopped at the API call: the sandbox has no key or network.')
  const mobileTime = host.querySelector('.lp-result-meta .lp-recent-mobile-when time')
  const desktopTime = host.querySelector('td.lp-recent-when time')
  expect(mobileTime?.getAttribute('datetime')).toBe(check.created_at)
  expect(mobileTime?.textContent).toBe(desktopTime?.textContent)
  const mobileCounts = host.querySelector('.lp-recent-mobile-counts')!
  expect(Array.from(mobileCounts.children).map(child => child.textContent)).toEqual([
    `Broken ${count}`, `${count} partial ${count === 1 ? 'fix' : 'fixes'}`,
  ])
})
