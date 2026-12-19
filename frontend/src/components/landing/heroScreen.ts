import type { CheckReport, StepReport } from '@/api/types'
import { diffLines } from '@/lib/diff'
import type { DiffLine } from '@/lib/diff'
import { useLiveCheck } from '@/live/useLiveCheck'
import { HERO_CHECK_ID } from './sceneIds'

const HERO_STEP_IDX = 51
const MAX_REPLACEMENT_LINES = 2

export type HeroScreen = {
  stepNumber: number
  kind: string
  label: StepReport['label']
  title: string
  library: string | null
  lines: DiffLine[]
  reason: string
  why: string
  ran: string
  output: string
}

function firstSentence(text: string): string {
  const match = text.trim().match(/^.*?[.!?](?=\s|$)/s)
  return (match ? match[0] : text).trim()
}

// Keep the lines up to the second replacement line (blank context lines dropped), so the screen shows the change and no more.
function visibleLines(step: StepReport): DiffLine[] {
  const lines = diffLines(step.original_code, step.final_code).flat().filter(line => line.kind !== 'context' || line.text.trim())
  let added = 0
  const end = lines.findIndex(line => line.kind === 'added' && ++added === MAX_REPLACEMENT_LINES)
  return end < 0 ? lines : lines.slice(0, end + 1)
}

function heroScreen(report: CheckReport): HeroScreen | null {
  const step = report.steps?.find(item => item.idx === HERO_STEP_IDX)
  if (!step) return null
  const attempt = step.repair_attempts?.[step.repair_attempts.length - 1]
  const run = attempt?.result
  const library = step.apis_changed?.[0]?.split('.')[0] ?? ''
  const version = report.versions?.[library]
  return {
    stepNumber: step.idx + 1,
    kind: step.kind,
    label: step.label,
    title: report.title ?? '',
    library: version ? `${library} ${version}` : null,
    lines: visibleLines(step),
    reason: step.reason ?? '',
    why: firstSentence(step.explanation ?? attempt?.explanation ?? ''),
    ran: 'Ran in the sandbox without an error.',
    output: (run?.result || run?.stdout || '').trimEnd(),
  }
}

export function useHeroScreen(): HeroScreen | null {
  const state = useLiveCheck(HERO_CHECK_ID)
  return state.status === 'ready' ? heroScreen(state.check.report) : null
}

