import { useEffect, useState } from 'react'
import { ArrowRight, X } from 'lucide-react'
import { Link } from 'react-router'
import { loadRecentChecks } from '@/api/checkSource'
import type { RecentCheck } from '@/api/checkSource'
import { Skeleton } from '@/components/ui/skeleton'
import { checkCache, type RecentChecksSnapshot } from '@/lib/checkCache'
import { useDelayedFlag } from '@/lib/useDelayedFlag'
import { formatRecentCheck } from './caseStudies'

type State = { status: 'loading' } | { status: 'error' } | RecentChecksSnapshot

const INITIAL_ROWS = 6

function RecentRow({ check, loadedAt }: { check: RecentCheck; loadedAt: number }) {
  const row = formatRecentCheck(check, loadedAt)
  const counts = [
    { label: 'Works', value: row.works },
    { label: 'Broken', value: row.broken },
    { label: 'Fixed', value: row.fixed, unverified: row.unverified },
    { label: "Can't verify", value: row.cantVerify },
  ]

  return (
    <tr className="lp-result-row lp-recent-row" role="row">
      <th className="lp-result-title" scope="row" role="rowheader">
        <Link className="lp-recent-link" to={`/checks/${encodeURIComponent(check.id)}`}>{row.title}</Link>
        <span className="lp-result-meta">
          {row.host}{row.status && ` · ${row.status}`}
          {row.when && <span className="lp-recent-mobile-when"> · <time dateTime={check.created_at}>{row.when}</time></span>}
        </span>
      </th>
      {counts.map(({ label, value, unverified }) => (
        <td key={label} className="lp-result-count lp-recent-desktop-count" role="cell">
          <span className="lp-result-mobile-label" aria-hidden="true">{label}</span>
          <span data-zero={value === '–'}>{value}</span>
          {!!unverified && (
            <span className="lp-result-note" title="Ran past the broken line, then stopped at the API call: the sandbox has no key or network.">+{unverified} partial {unverified === 1 ? 'fix' : 'fixes'}</span>
          )}
        </td>
      ))}
      <td className="lp-recent-mobile-counts" colSpan={4} role="cell">
        {counts.filter(({ value }) => value !== '–').map(({ label, value }) => (
          <span key={label}>{label} {value}</span>
        ))}
        {row.unverified > 0 && <span title="Ran past the broken line, then stopped at the API call: the sandbox has no key or network.">
          {row.unverified} partial {row.unverified === 1 ? 'fix' : 'fixes'}
        </span>}
      </td>
      <td className="lp-recent-when" role="cell">
        {row.when ? <time dateTime={check.created_at}>{row.when}</time> : '–'}
      </td>
    </tr>
  )
}

function RecentSkeletonRow() {
  return (
    <tr className="lp-result-row lp-recent-row">
      <th className="lp-result-title" scope="row">
        <Skeleton className="h-4 w-3/4" />
        <Skeleton className="mt-1 h-3 w-1/3" />
      </th>
      {[0, 1, 2, 3].map(column => (
        <td key={column} className="lp-result-count">
          <Skeleton className="inline-block h-3 w-8 md:w-4" />
        </td>
      ))}
      <td className="lp-recent-when"><Skeleton className="inline-block h-3 w-12" /></td>
    </tr>
  )
}

export function RecentChecks() {
  const [state, setState] = useState<State>(() => checkCache.recent ?? { status: 'loading' })
  const [expanded, setExpanded] = useState(false)
  const showSkeleton = useDelayedFlag(state.status === 'loading')

  const [reload, setReload] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    loadRecentChecks(controller.signal)
      .then(checks => {
        if (controller.signal.aborted) return
        const snapshot: RecentChecksSnapshot = { status: 'ready', checks, loadedAt: Date.now() }
        checkCache.recent = snapshot
        setState(snapshot)
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setState(previous => previous.status === 'ready' ? previous : checkCache.recent ?? { status: 'error' })
        }
      })
    return () => controller.abort()
  }, [reload])

  return (
    <section
      className="lp-evidence-section lp-recent" id="recent" aria-labelledby="recent-heading"
      aria-busy={showSkeleton || undefined}
    >
      <h2 id="recent-heading">Recent checks</h2>
      {showSkeleton && <span className="sr-only">Loading</span>}
      {state.status === 'error' && <p className="lp-muted">Recent checks could not be loaded. <button type="button" className="lp-case-link" onClick={() => setReload(value => value + 1)}>Retry</button></p>}
      {state.status === 'ready' && state.checks.length === 0 && <p className="lp-muted">No checks yet.</p>}
      {(showSkeleton || (state.status === 'ready' && state.checks.length > 0)) && (
        <>
          <table
            id="recent-checks-table" className="lp-results-table lp-recent-table" role="table"
            aria-labelledby="recent-heading" aria-hidden={showSkeleton || undefined}
          >
            <colgroup>
              <col />
              <col className="lp-recent-count-column" span={3} />
              <col className="lp-recent-unchecked-column" />
              <col className="lp-recent-time-column" />
            </colgroup>
            <thead role="rowgroup">
              <tr role="row">
                <th scope="col" role="columnheader">Tutorial</th>
                <th className="lp-result-align" scope="col" role="columnheader">
                  <span className="lp-mark-dot lp-mark-works" aria-hidden="true" />Works
                </th>
                <th className="lp-result-align" scope="col" role="columnheader">
                  <X className="lp-mark-broken" aria-hidden="true" />Broken
                </th>
                <th className="lp-result-align" scope="col" role="columnheader">
                  <span className="lp-mark-dot lp-mark-fixed" aria-hidden="true" />Fixed
                </th>
                <th className="lp-result-align" scope="col" role="columnheader">
                  <span className="lp-mark-dot lp-mark-unchecked" aria-hidden="true" />Can't verify
                </th>
                <th className="lp-result-align" scope="col" role="columnheader">When</th>
              </tr>
            </thead>
            <tbody role="rowgroup">
              {showSkeleton
                ? Array.from({ length: INITIAL_ROWS }, (_, index) => <RecentSkeletonRow key={index} />)
                : state.status === 'ready' && (expanded ? state.checks : state.checks.slice(0, INITIAL_ROWS)).map(check => (
                  <RecentRow key={check.id} check={check} loadedAt={state.loadedAt} />
                ))}
            </tbody>
          </table>
          {state.status === 'ready' && state.checks.length > INITIAL_ROWS && (
            <button
              className="lp-recent-more"
              type="button"
              aria-expanded={expanded}
              aria-controls="recent-checks-table"
              onClick={() => setExpanded(value => !value)}
            >
              <span>{expanded ? 'Show fewer' : `Show all ${state.checks.length}`}</span>
              {!expanded && <ArrowRight size={14} aria-hidden="true" />}
            </button>
          )}
        </>
      )}
    </section>
  )
}
