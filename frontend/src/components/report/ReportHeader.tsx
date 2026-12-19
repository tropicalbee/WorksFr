import { ArrowUpRight } from 'lucide-react'
import type { CheckReport, EventBlock, Label } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { StatusLabel } from './StatusLabel'
import { reportCounts, reportDate, reportFacts, reportSourceUrl, reportTitle } from './reportSummary'

type ReportHeaderProps = {
  report: CheckReport
  blocks: EventBlock[]
  sample?: boolean
}

export function ReportHeader({ report, blocks, sample = false }: ReportHeaderProps) {
  const counts = reportCounts(report)
  const title = reportTitle(report)
  const sourceUrl = reportSourceUrl(report)
  const date = reportDate(report)
  const outputCompared = report.score?.output_compared ?? 0
  const outputDiffers = report.score?.output_differs ?? 0
  const outputSummary = outputDiffers
    ? `Output differs from the tutorial in ${outputDiffers} of ${outputCompared} steps that show output`
    : outputCompared === 1
      ? 'Output matches the tutorial in the one step that shows output'
      : `Output matches the tutorial in all ${outputCompared} steps that show output`
  const facts = reportFacts(report, blocks)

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
              <li key={label}>
                <StatusLabel status={label} count={counts[label] ?? 0} />
                {label === 'broken' && (counts.fixed ?? 0) > 0 && (
                  <span className="metadata">
                    {counts.fixed} {counts.fixed === 1 ? 'replacement ran' : 'replacements ran'}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </header>
  )
}
