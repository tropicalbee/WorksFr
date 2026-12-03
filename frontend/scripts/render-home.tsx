import { Fragment } from 'react'
import { renderToString } from 'react-dom/server'
import { Link, StaticRouter } from 'react-router'
import type { RecentCheck } from '../src/api/checkSource'
import type { CaseStudyData } from '../src/components/landing/caseStudies'
import { checkCache } from '../src/lib/checkCache'
import HomePage from '../src/pages/HomePage'

type HomeSeed = { caseStudies: CaseStudyData; checks: RecentCheck[]; loadedAt: number }

export function renderHome(seed: HomeSeed, showcase: boolean): string {
  checkCache.caseStudies = seed.caseStudies
  checkCache.recent = { status: 'ready', checks: seed.checks, loadedAt: seed.loadedAt }
  return renderToString(
    <StaticRouter location="/">
      <Fragment>
        {showcase && <aside className="border-b border-border bg-card px-4 py-2 text-center text-sm">
          Showcase: saved reports from real checks.{' '}
          <Link to="/try" className="underline underline-offset-2">Run WorksFr yourself</Link> to check your own tutorial.
        </aside>}
        <HomePage />
      </Fragment>
    </StaticRouter>,
  )
}
