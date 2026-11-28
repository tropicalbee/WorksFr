// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchCheckReport, openCheckEvents } from '@/api/checkSource'
import type { CheckReport } from '@/api/types'
import { checkCache } from '@/lib/checkCache'
import { useLiveCheck } from './useLiveCheck'

vi.mock('@/api/checkSource', () => ({ fetchCheckReport: vi.fn(), openCheckEvents: vi.fn() }))

const report: CheckReport = {
  id: 'sample', source: 'https://example.test/tutorial', source_kind: 'url',
  date_source: 'unknown', status: 'running', created_at: '2026-01-01T00:00:00Z',
}
const fetch = vi.mocked(fetchCheckReport)
const open = vi.mocked(openCheckEvents)
let root: ReturnType<typeof createRoot> | undefined

class Stream extends EventTarget {
  readonly close = vi.fn()
}

function Probe() {
  const state = useLiveCheck(report.id)
  return state.status === 'ready' ? <p>{state.check.report.status} {state.check.report.error}</p> : <p>{state.status}</p>
}

async function mount() {
  const host = document.createElement('div')
  const current = createRoot(host)
  root = current
  await act(async () => current.render(<Probe />))
  return host
}

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  checkCache.finished.clear()
  fetch.mockReset()
  open.mockReset()
})

afterEach(() => {
  act(() => root?.unmount())
  vi.unstubAllGlobals()
})

it.each(['done', 'failed'] as const)('revisits a %s report without another fetch', async (status) => {
  fetch.mockResolvedValueOnce(Response.json({ ...report, status }))
  expect((await mount()).textContent?.trim()).toBe(status)
  act(() => root?.unmount())
  expect((await mount()).textContent?.trim()).toBe(status)
  expect(fetch).toHaveBeenCalledTimes(1)
  expect(open).not.toHaveBeenCalled()
})

it('refetches running reports and saves the final state from live events', async () => {
  fetch.mockImplementation(async () => Response.json(report))
  const first = new Stream()
  const second = new Stream()
  open.mockReturnValueOnce(first as unknown as EventSource)
    .mockReturnValueOnce(second as unknown as EventSource)
  expect((await mount()).textContent?.trim()).toBe('running')
  act(() => root?.unmount())
  expect(first.close).toHaveBeenCalled()

  const revisited = await mount()
  expect(revisited.textContent?.trim()).toBe('running')
  expect(open).toHaveBeenCalledTimes(2)
  await act(async () => {
    second.dispatchEvent(new MessageEvent('failed', {
      lastEventId: '1', data: JSON.stringify({ type: 'failed', error: 'Stopped' }),
    }))
  })
  expect(revisited.textContent).toBe('failed Stopped')
  expect(second.close).toHaveBeenCalled()
  act(() => root?.unmount())
  expect((await mount()).textContent).toBe('failed Stopped')
  expect(fetch).toHaveBeenCalledTimes(2)
})

it.each([404, 503])('refetches after an HTTP %s response', async (status) => {
  fetch.mockImplementation(async () => new Response(null, { status }))
  const expected = status === 404 ? 'not_found' : 'error'
  expect((await mount()).textContent).toBe(expected)
  act(() => root?.unmount())
  expect((await mount()).textContent).toBe(expected)
  expect(fetch).toHaveBeenCalledTimes(2)
})
