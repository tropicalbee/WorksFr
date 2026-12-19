import type { CheckReport, EventBlock, Label } from '@/api/types'

export type ReportCounts = Record<Label | 'fixed', number>

function isRunnable(kind: EventBlock['kind']): boolean {
  return kind === 'python' || kind === 'repl'
}

export function reportCounts(report: CheckReport): ReportCounts {
  const steps = report.steps ?? []
  return (report.score ?? steps.reduce((counts, step) => {
    if (step.label) counts[step.label]++
    if (step.label === 'broken' && step.verdict === 'fixed') counts.fixed++
    return counts
  }, { works: 0, deprecated: 0, broken: 0, cant_verify: 0, fixed: 0 })) as ReportCounts
}

export function reportTitle(report: CheckReport): string {
  return report.title || (report.status === 'failed' ? report.source : '') || 'Untitled tutorial'
}

export function reportSourceUrl(report: CheckReport): string | null {
  return report.source_kind !== 'paste' && /^https?:\/\//i.test(report.source) ? report.source : null
}

export function reportDate(report: CheckReport): string | null {
  return report.published
    ? new Intl.DateTimeFormat('en', {
      year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC',
    }).format(new Date(`${report.published}T00:00:00Z`))
    : null
}

export function reportFacts(report: CheckReport, blocks: EventBlock[] = []): string {
  const steps = report.steps ?? []
  if (report.status === 'running') {
    const completed = steps.filter(step => isRunnable(step.kind) && step.label).length
    const total = blocks.filter(block => isRunnable(block.kind)).length
    return `Checked ${completed} of ${total} steps so far`
  }
  if (report.score) return `${report.score.still_run} of ${report.score.checked} checkable steps still run`
  return 'No checkable steps were reported.'
}
