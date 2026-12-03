import type { RecentCheck } from '@/api/checkSource'
import type { LiveCheck } from '@/live/reducer'
import type { CaseStudyData } from '@/components/landing/caseStudies'

export type RecentChecksSnapshot = { status: 'ready'; checks: RecentCheck[]; loadedAt: number }

const REPORT_LIMIT = 20

export const checkCache = {
  caseStudies: null as CaseStudyData | null,
  recent: null as RecentChecksSnapshot | null,
  finished: new Map<string, LiveCheck>(),
}

export function rememberFinishedCheck(id: string, check: LiveCheck) {
  if (check.report.status !== 'done' && check.report.status !== 'failed') return
  checkCache.finished.delete(id)
  checkCache.finished.set(id, check)
  if (checkCache.finished.size > REPORT_LIMIT) {
    const oldest = checkCache.finished.keys().next()
    if (!oldest.done) checkCache.finished.delete(oldest.value)
  }
}
