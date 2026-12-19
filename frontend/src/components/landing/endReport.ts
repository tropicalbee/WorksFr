import type { CheckReport } from '@/api/types'
import { useLiveCheck } from '@/live/useLiveCheck'
import { END_CHECK_ID } from './sceneIds'

export function useEndReport(): CheckReport | null {
  const state = useLiveCheck(END_CHECK_ID)
  return state.status === 'ready' ? state.check.report : null
}

// The end screen has little room, so it drops a trailing " - Site" from the title (the last segment, when it is one word).
export function endTitle(title: string): string {
  const match = title.match(/^(.*\S)\s+-\s+\S+$/)
  return match ? match[1] : title
}
