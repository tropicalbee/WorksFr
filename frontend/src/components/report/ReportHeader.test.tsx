import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import type { CheckReport, StepReport } from '@/api/types'
import { ReportHeader } from './ReportHeader'

const report: CheckReport = {
  id: 'partial', source_kind: 'paste', source: 'Pasted code', status: 'done',
  created_at: '2026-12-03T00:00:00Z', date_source: 'unknown',
}
const step: StepReport = {
  idx: 0, kind: 'python', original_code: 'old()', final_code: 'new()',
  label: 'broken', verdict: 'fixed_unverified', reason: '', explanation: '',
  output: '', low_confidence: false,
}

it('uses score counts and combines complete and partial fixes', () => {
  const markup = renderToStaticMarkup(<ReportHeader blocks={[]} report={{
    ...report, steps: [], score: {
      works: 0, deprecated: 0, broken: 3, cant_verify: 0, fixed: 1,
      fixed_unverified: 2, still_run: 0, checked: 3, ratio: 0, output_compared: 0, output_differs: 0,
    },
  }} />)
  expect(markup).toContain('1 replacement ran · 2 partial fixes: ran past the broken line, stopped at the API call')
  expect(markup).toContain('</ul><p class="metadata report-repairs report-repairs-desktop">1 replacement ran')
  expect(markup).toContain('1 replacement ran · 2 partial fixes: stopped at the API call')
  expect(markup).toContain('<li data-zero="true">')
})

it('counts partial fixes from broken steps when there is no score', () => {
  const markup = renderToStaticMarkup(<ReportHeader blocks={[]} report={{
    ...report, steps: [step, { ...step, idx: 1, label: 'cant_verify' }],
  }} />)
  expect(markup).toContain('1 partial fix: ran past the broken line, stopped at the API call')
  expect(markup).not.toContain('replacement ran')
})

it('omits the partial fix note when none were reported', () => {
  const markup = renderToStaticMarkup(<ReportHeader blocks={[]} report={report} />)
  expect(markup).not.toContain('partial fix')
})
