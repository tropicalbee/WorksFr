import { useRef } from 'react'
import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router'
import type { CheckReport, Label } from '@/api/types'
import { StatusLabel } from '@/components/report/StatusLabel'
import { reportCounts, reportDate, reportFacts, reportTitle } from '@/components/report/reportSummary'
import { endTitle } from './endReport'
import { END_CHECK_ID } from './sceneIds'
import { useScreenFit } from './sceneHooks'
import './scene.css'

const LABELS: Label[] = ['works', 'deprecated', 'broken', 'cant_verify']

function host(source: string): string {
  try { return new URL(source).hostname.replace(/^www\./, '') } catch { return source }
}

// The report header on the night monitor; the fixed-size canvas is scaled to the screen by the parent.
export function EndReport({ report }: { report: CheckReport }) {
  const counts = reportCounts(report)
  const date = reportDate(report)
  return (
    <div className="lp-end" data-ui>
      <p className="lp-end-k">Tutorial</p>
      <p className="lp-end-h">{endTitle(reportTitle(report))}</p>
      <p className="lp-end-u">{host(report.source)}{date && ` · Published ${date}`}</p>
      <p className="lp-end-s">{reportFacts(report)}</p>
      <ul className="lp-end-row" aria-label="Step counts">
        {LABELS.map(label => (
          <li key={label}>
            <StatusLabel status={label} count={counts[label] ?? 0} />
            {label === 'broken' && (counts.fixed ?? 0) > 0 && (
              <small>{counts.fixed} {counts.fixed === 1 ? 'replacement ran' : 'replacements ran'}</small>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

// The night desk photo with the report on its monitor.
export function EndFrame({ report }: { report: CheckReport | null }) {
  const screenRef = useRef<HTMLDivElement>(null)
  useScreenFit(screenRef, '.lp-end', report !== null)
  return (
    <div className="lp-he-frame">
      <div className="lp-he-stage">
        <img className="lp-hs-photo" src="/scenes/end-desk.webp" width={1672} height={941} alt="" loading="lazy" decoding="async" />
        <div className="lp-hs-screen" ref={screenRef}>{report && <EndReport report={report} />}</div>
      </div>
    </div>
  )
}

// The call to action that follows the scroll scene.
export function EndScene() {
  return (
    <section className="lp-he" aria-labelledby="lp-he-h">
      <div className="lp-he-copy">
        <h2 id="lp-he-h">Your tutorial is next.</h2>
        <Link className="lp-hs-btn lp-hs-btn-main" to="/try">Run it on your machine <ArrowRight aria-hidden="true" /></Link>
        <p className="lp-he-alt"><Link className="lp-he-link" to={`/checks/${END_CHECK_ID}`}>Or open this report</Link></p>
      </div>
    </section>
  )
}
