import { useEffect, useState } from 'react'
import { fetchCheckReport, openCheckEvents } from '@/api/checkSource'
import { checkCache, rememberFinishedCheck } from '@/lib/checkCache'
import { applyEvent, initialLiveCheck } from './reducer'
import type { CheckEvent, LiveCheck } from './reducer'

type CheckLoadState =
  | { status: 'loading' }
  | { status: 'not_found'; detail: string | null }
  | { status: 'error'; detail: string | null }
  | { status: 'ready'; check: LiveCheck }

const eventTypes = [
  'extracted', 'environment', 'step_started', 'step_result',
  'repair_attempt', 'step_final', 'done', 'failed', 'rate_limit_wait',
] as const satisfies readonly CheckEvent['type'][]

export async function responseDetail(response: Response): Promise<string | null> {
  try {
    const body = await response.json() as { detail?: unknown } | null
    const detail = body?.detail
    if (typeof detail === 'string' && detail.trim()) return detail
    if (Array.isArray(detail)) {
      const message: unknown = detail[0]?.msg
      if (typeof message === 'string' && message.trim()) return message
    }
  } catch {
    // A server or proxy may respond without JSON.
  }
  return null
}

export const backendUnreachable = 'Could not reach the server. Start the backend and try again.'
export const checkStartFailed = "The server couldn't start the check. Try again."

export function useLiveCheck(id: string): CheckLoadState {
  const [loaded, setLoaded] = useState<{ id: string; result: CheckLoadState } | null>(null)

  useEffect(() => {
    if (checkCache.finished.has(id)) return
    const controller = new AbortController()
    let disposed = false
    let stream: EventSource | null = null
    let current: LiveCheck | null = null

    function publish(result: CheckLoadState) {
      if (!disposed) setLoaded({ id, result })
    }

    async function load() {
      try {
        const response = await fetchCheckReport(id, controller.signal)
        if (disposed) return
        if (!response.ok) {
          const detail = await responseDetail(response)
          publish({ status: response.status === 404 ? 'not_found' : 'error', detail })
          return
        }
        const report = await response.json() as LiveCheck['report']
        if (disposed) return
        current = initialLiveCheck(report)
        rememberFinishedCheck(id, current)
        publish({ status: 'ready', check: current })
        if (report.status !== 'running') return

        stream = openCheckEvents(id)
        if (!stream) return
        for (const type of eventTypes) {
          stream.addEventListener(type, (message: MessageEvent<string>) => {
            if (disposed || !current) return
            try {
              const seq = Number(message.lastEventId)
              if (!/^\d+$/.test(message.lastEventId) || !Number.isSafeInteger(seq)) {
                throw new Error('Invalid event sequence')
              }
              const event = JSON.parse(message.data) as CheckEvent
              if (!event || event.type !== type) throw new Error('Invalid event type')
              const next = applyEvent(current, seq, event, Date.now())
              if (next === current) return
              current = next
              publish({ status: 'ready', check: current })
              if (current.report.status !== 'running') {
                rememberFinishedCheck(id, current)
                stream?.close()
              }
            } catch {
              stream?.close()
              publish({ status: 'error', detail: null })
            }
          })
        }
        stream.onerror = () => {
          // CONNECTING is transient: native EventSource reconnects with Last-Event-ID.
          if (stream?.readyState === EventSource.CLOSED && current?.report.status === 'running') {
            publish({
              status: 'error',
              detail: 'Live updates stopped before the check finished. Reopen this check to see its latest status.',
            })
          }
        }
      } catch (error) {
        if (!disposed) {
          publish({ status: 'error', detail: error instanceof TypeError ? backendUnreachable : null })
        }
      }
    }

    void load()
    return () => {
      disposed = true
      controller.abort()
      stream?.close()
    }
  }, [id])

  const cached = checkCache.finished.get(id)
  if (cached) return { status: 'ready', check: cached }
  return loaded?.id === id ? loaded.result : { status: 'loading' }
}
