// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import type { CheckReport, EventBlock } from '@/api/types'
import { ReportView } from './ReportView'

vi.mock('@/components/SiteHeader', () => ({ SiteHeader: () => null }))
vi.mock('@/components/landing/LandingFooter', () => ({ LandingFooter: () => null }))

const report: CheckReport = {
  id: 'hash-check',
  source_kind: 'url',
  source: 'https://example.com/tutorial',
  status: 'running',
  created_at: '2026-11-25T09:00:00+00:00',
  date_source: 'unknown',
  steps: [],
}
const block = (idx: number): EventBlock => ({ idx, kind: 'python', code: 'x = 1', video_timestamp: null, low_confidence: false })

afterEach(() => {
  vi.unstubAllGlobals()
  window.location.hash = ''
})

it('scrolls to the hashed step once it renders and highlights it', () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const scrolled: Element[] = []
  Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this) }
  window.location.hash = '#step-2'
  const host = document.createElement('div')
  document.body.append(host)
  const root = createRoot(host)
  const render = (blocks: EventBlock[]) => act(() => root.render(
    <ReportView report={report} liveState={{ runningStepIndex: null, pendingBlocks: blocks }} />,
  ))

  render([block(0)])
  expect(scrolled).toEqual([])

  render([block(0), block(1)])
  const target = host.querySelector('#step-2')
  expect(scrolled).toEqual([target])
  expect(target?.classList.contains('step-flash')).toBe(true)

  render([block(0), block(1), block(2)])
  expect(scrolled).toHaveLength(1)
  act(() => root.unmount())
})
