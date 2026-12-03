import { ArrowUpRight } from 'lucide-react'
import type { CheckReport, EventBlock, Label } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { StatusLabel } from './StatusLabel'

type ReportHeaderProps = {
  report: CheckReport
  blocks: EventBlock[]
  sample?: boolean
}

function isRunnable(kind: EventBlock['kind']): boolean {
  return kind === 'python' || kind === 'repl'
}

export function ReportHeader({ report, blocks, sample = false }: ReportHeaderProps) {
  const steps = report.steps ?? []
  const counts = report.score ?? steps.reduce((counts, step) => {
    if (step.label) counts[step.label]++
    if (step.label === 'broken' && step.verdict === 'fixed') counts.fixed++
    if (step.label === 'broken' && step.verdict === 'fixed_unverified') counts.fixed_unverified++
    return counts
  }, { works: 0, deprecated: 0, broken: 0, cant_verify: 0, fixed: 0, fixed_unverified: 0 })
  const repairs = [
    (counts.fixed ?? 0) > 0 ? `${counts.fixed} ${counts.fixed === 1 ? 'replacement ran' : 'replacements ran'}` : '',
    (counts.fixed_unverified ?? 0) > 0
      ? `${counts.fixed_unverified} partial ${counts.fixed_unverified === 1 ? 'fix' : 'fixes'}: ran past the broken line, stopped at the API call`
      : '',
  ].filter(Boolean).join(' · ')
  const mobileRepairs = [
    (counts.fixed ?? 0) > 0 ? `${counts.fixed} ${counts.fixed === 1 ? 'replacement ran' : 'replacements ran'}` : '',
    (counts.fixed_unverified ?? 0) > 0
      ? `${counts.fixed_unverified} partial ${counts.fixed_unverified === 1 ? 'fix' : 'fixes'}: stopped at the API call`
      : '',
  ].filter(Boolean).join(' · ')
  const title = report.title || (report.status === 'failed' ? report.source : '') || 'Untitled tutorial'
  const sourceUrl = report.source_kind !== 'paste' && /^https?:\/\//i.test(report.source)
    ? report.source : null
  const date = report.published
    ? new Intl.DateTimeFormat('en', {
      year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC',
    }).format(new Date(`${report.published}T00:00:00Z`))
    : null
  const completed = steps.filter(step => isRunnable(step.kind) && step.label).length
  const total = blocks.filter(block => isRunnable(block.kind)).length
  const outputCompared = report.score?.output_compared ?? 0
  const outputDiffers = report.score?.output_differs ?? 0
  const outputSummary = outputDiffers
    ? `Output differs from the tutorial in ${outputDiffers} of ${outputCompared} steps that show output`
    : outputCompared === 1
      ? 'Output matches the tutorial in the one step that shows output'
      : `Output matches the tutorial in all ${outputCompared} steps that show output`
  let facts = 'No checkable steps were reported.'
  if (report.status === 'running') facts = `Checked ${completed} of ${total} steps so far`
  else if (report.score) facts = `${report.score.still_run} of ${report.score.checked} checkable steps still run`

  return (
    <header className="report-header">
      <div className="eyebrow">
        Tutorial
        {sample && <Badge variant="outline">Sample data</Badge>}
      </div>
      <h1 className="wrap-anywhere">{title}</h1>
      <div className="source-row">
        {sourceUrl ? (
          <a href={sourceUrl} target="_blank" rel="noopener noreferrer">
            {report.source}
            <ArrowUpRight aria-hidden="true" />
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        ) : <span>{report.source}</span>}
        {date && (
          <span>Published {date}{report.date_source === 'estimate' ? ' (estimated)' : ''}</span>
        )}
      </div>
      {report.status !== 'failed' && (
        <>
          <p className="report-facts" aria-live="polite">{facts}</p>
          {outputCompared > 0 && <p className="metadata mt-2">{outputSummary}</p>}
          <ul className="count-row" aria-label="Step counts">
            {(['works', 'deprecated', 'broken', 'cant_verify'] as Label[]).map(label => (
              <li key={label} data-zero={(counts[label] ?? 0) === 0}>
                <StatusLabel status={label} count={counts[label] ?? 0} />
              </li>
            ))}
          </ul>
          {repairs && <>
            <p className="metadata report-repairs report-repairs-desktop">{repairs}</p>
            <p className="metadata report-repairs report-repairs-mobile">{mobileRepairs}</p>
          </>}
        </>
      )}
    </header>
  )
}
