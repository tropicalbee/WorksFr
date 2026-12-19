// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { fetchCheckReport, openCheckEvents } from '@/api/checkSource'
import type { CheckReport, StepReport } from '@/api/types'
import { checkCache } from '@/lib/checkCache'
import type { CheckEvent } from '@/live/reducer'
import CheckPage from './CheckPage'

vi.mock('@/api/checkSource', () => ({ fetchCheckReport: vi.fn(), openCheckEvents: vi.fn(), isShowcase: false }))
vi.mock('@/components/SiteHeader', () => ({ SiteHeader: () => null }))
vi.mock('@/components/landing/LandingFooter', () => ({ LandingFooter: () => null }))

let root: ReturnType<typeof createRoot> | undefined

const runningReport: CheckReport = {
  id: 'edge', status: 'running', source: 'https://example.test/tutorial',
  source_kind: 'url', date_source: 'unknown', created_at: '2026-01-01T00:00:00Z',
}

class CheckStream extends EventTarget {
  static readonly CONNECTING = 0
  static readonly CLOSED = 2
  readyState = 1
  onerror?: (event: Event) => void
  readonly close = vi.fn()
  private sequence = 0

  async emit(event: CheckEvent) {
    await act(async () => {
      this.dispatchEvent(new MessageEvent(event.type, {
        lastEventId: String(++this.sequence), data: JSON.stringify(event),
      }))
    })
  }

  async interrupt(state: number) {
    await act(async () => {
      this.readyState = state
      this.onerror?.(new Event('error'))
    })
  }
}

async function mountCheck() {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  const current = createRoot(host)
  root = current
  await act(async () => current.render(
    <MemoryRouter initialEntries={['/checks/edge']}>
      <Routes><Route path="/checks/:id" element={<CheckPage />} /></Routes>
    </MemoryRouter>,
  ))
  return host
}

async function mountRunningCheck(report: CheckReport = runningReport) {
  const stream = new CheckStream()
  vi.stubGlobal('EventSource', CheckStream)
  vi.mocked(openCheckEvents).mockReturnValueOnce(stream as unknown as EventSource)
  vi.mocked(fetchCheckReport).mockResolvedValueOnce(Response.json(report))
  return { host: await mountCheck(), stream }
}

const step: StepReport = {
  idx: 0, kind: 'python', original_code: 'import pandas', final_code: 'import pandas',
  label: 'works', reason: '', explanation: '', output: '', low_confidence: false,
}

afterEach(() => {
  act(() => root?.unmount())
  checkCache.finished.clear()
  vi.unstubAllGlobals()
})

it.each([
  [200, 'WorksFr needs Docker to run the code. Start Docker Desktop and try again.'],
  [403, "This page's address isn't in CORS_ORIGINS in backend/.env. Add it and restart the backend."],
  [404, "This check doesn't exist. Start a new check."],
])('shows the backend message for HTTP %s', async (status, message) => {
  const report = { ...runningReport, status: 'failed', error: message }
  vi.mocked(fetchCheckReport).mockResolvedValueOnce(
    Response.json(status === 200 ? report : { detail: message }, { status }),
  )
  const host = await mountCheck()
  expect(host.textContent).toContain(message)
})

it.each([
  ['empty page', 'No code blocks were found. Use the bookmarklet or Paste code.'],
  ['unsupported languages', "WorksFr couldn't find runnable code. Paste Python, JavaScript, TypeScript, C or C++ code."],
  ['oversized notebook', 'This notebook has 151 runnable cells. WorksFr checks at most 150. Split the notebook into smaller files and upload one.'],
])('shows the failure event for %s', async (scenario, error) => {
  const report: CheckReport = scenario === 'oversized notebook'
    ? { ...runningReport, source_kind: 'notebook', source: 'large.ipynb' }
    : runningReport
  const { host, stream } = await mountRunningCheck(report)
  await stream.emit({ type: 'failed', error })
  expect(host.querySelector('[role=alert] h2')?.textContent).toBe(error)
  expect(stream.close).toHaveBeenCalled()
})

it('shows a failed install in the environment and on the affected step', async () => {
  const { host, stream } = await mountRunningCheck()
  await stream.emit({ type: 'environment', versions: {}, failed_packages: ['pandas'], install_pins: [] })
  const reason = "pandas didn't install in the sandbox, so this step couldn't run."
  await stream.emit({ type: 'step_final', step: {
    ...step, label: 'cant_verify', reason,
    error: { type: 'ModuleNotFoundError', message: "No module named 'pandas'", traceback: '' },
  } })
  expect(host.querySelector('.failed-packages h3')?.textContent).toBe('Could not install')
  expect(host.querySelector('.failed-packages li')?.textContent).toBe('pandas')
  expect(host.querySelector('#step-1 .reason')?.textContent).toBe(reason)
})

it('shows the step reason when all repair providers are unavailable', async () => {
  const { host, stream } = await mountRunningCheck()
  const reason = 'Repairs are paused because every AI provider is unavailable or rate limited. The check still labels steps.'
  await stream.emit({ type: 'step_final', step: {
    ...step, original_code: "int('bad')", final_code: "int('bad')", label: 'broken', reason,
    error: { type: 'ValueError', message: "invalid literal for int() with base 10: 'bad'", traceback: '' },
  } })
  expect(host.querySelector('#step-1 .reason')?.textContent).toBe(reason)
})

it('shows a countdown during a provider rate-limit wait', async () => {
  const { host, stream } = await mountRunningCheck()
  await stream.emit({ type: 'rate_limit_wait', provider: 'test-provider', seconds: 12 })
  expect(host.textContent).toMatch(/Waiting \d+ s for the AI provider's rate limit/)
  await stream.emit({ type: 'step_final', step })
  expect(host.textContent).not.toContain("for the AI provider's rate limit")
})

it('shows the backend failure after a step has already finished', async () => {
  const { host, stream } = await mountRunningCheck()
  await stream.emit({ type: 'step_final', step })
  await stream.emit({ type: 'step_started', idx: 1 })
  const error = 'The check stopped because something went wrong. Try again. If it stops again, see the backend log.'
  await stream.emit({ type: 'failed', error })
  expect(host.querySelector('[role=alert] h2')?.textContent).toBe(error)
  expect(host.querySelector('[aria-label="Step 1"]')).not.toBeNull()
})

it('shows an interruption message when the stream closes before a terminal event', async () => {
  const { host, stream } = await mountRunningCheck()
  await stream.emit({ type: 'step_started', idx: 0 })
  const message = 'Live updates stopped before the check finished. Reopen this check to see its latest status.'
  await stream.interrupt(CheckStream.CONNECTING)
  expect(host.textContent).not.toContain(message)
  await stream.interrupt(CheckStream.CLOSED)
  expect(host.querySelector('[aria-live=polite]')?.textContent).toBe(message)
})
