import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { ReportView } from '@/components/report/ReportView'
import { SiteHeader } from '@/components/SiteHeader'
import { Skeleton } from '@/components/ui/skeleton'
import { useDelayedFlag } from '@/lib/useDelayedFlag'
import { useLiveCheck } from '@/live/useLiveCheck'

function RateLimitCountdown({ endsAt }: { endsAt: number }) {
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => {
      const current = Date.now()
      setNow(current)
      if (current >= endsAt) window.clearInterval(timer)
    }, 250)
    return () => window.clearInterval(timer)
  }, [endsAt])

  const seconds = Math.max(0, Math.ceil((endsAt - now) / 1000))
  if (seconds === 0) return null

  return (
    <div className="quiet mb-6 text-[13px] lg:ml-52">
      Waiting {seconds} s for the AI provider&apos;s rate limit
    </div>
  )
}

export default function CheckPage() {
  const { id = '' } = useParams<{ id: string }>()
  const state = useLiveCheck(id)
  const showSkeleton = useDelayedFlag(state.status === 'loading')

  if (state.status === 'ready') {
    const wait = state.check.wait
    return (
      <ReportView
        report={state.check.report}
        liveState={state.check.live}
        notice={wait && <RateLimitCountdown key={wait.endsAt} endsAt={wait.endsAt} />}
      />
    )
  }

  if (state.status === 'loading') {
    return (
      <>
        <SiteHeader width="report" />
        {showSkeleton && (
          <main className="report-page" aria-busy="true">
            <span className="sr-only">Loading</span>
            <div className="space-y-4 pb-8 pt-6" aria-hidden="true">
              <Skeleton className="h-10 w-3/4" />
              <Skeleton className="mb-8 h-4 w-2/5" />
              {[0, 1, 2].map(row => (
                <div className="step-card space-y-3 lg:ml-52" key={row}>
                  <Skeleton className="h-5 w-2/5" />
                  <Skeleton className="h-10 w-full" />
                </div>
              ))}
            </div>
          </main>
        )}
      </>
    )
  }

  const message = state.detail ?? (state.status === 'not_found'
    ? "This check doesn't exist. Start a new check."
    : "Couldn't load this check. Try opening it again.")

  return (
    <>
      <SiteHeader width="report" />
      <main className="report-page">
        <section className="failure-card" aria-live="polite">
          <p className="metadata">{message}</p>
        </section>
      </main>
    </>
  )
}
