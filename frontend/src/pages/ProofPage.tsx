import { useEffect, useState } from 'react'
import { useLocation } from 'react-router'
import { SiteHeader } from '@/components/SiteHeader'
import { CaseStudies } from '@/components/landing/CaseStudies.tsx'
import { LandingFooter } from '@/components/landing/LandingFooter'
import { RecentChecks } from '@/components/landing/RecentChecks'
import { loadCaseStudies } from '@/components/landing/caseStudies'
import type { CaseStudyData } from '@/components/landing/caseStudies'
import '@/components/landing/landing.css'

// Showcase only: the evidence that used to sit under the home page's hero.
export default function ProofPage() {
  const { hash } = useLocation()
  const [caseStudies, setCaseStudies] = useState<CaseStudyData | null>(null)
  const [caseError, setCaseError] = useState(false)
  const scrollTarget = hash === '#case-studies' && !caseStudies ? '' : hash

  useEffect(() => {
    const controller = new AbortController()
    void loadCaseStudies(controller.signal).then(data => {
      if (!controller.signal.aborted) setCaseStudies(data)
    }).catch(() => { if (!controller.signal.aborted) setCaseError(true) })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (scrollTarget) document.getElementById(scrollTarget.slice(1))?.scrollIntoView()
  }, [scrollTarget])

  return (
    <>
      <SiteHeader />
      <div className="lp-page">
        <main>
          <h1 className="sr-only">Proof: case studies and recent checks</h1>
          {caseStudies && <CaseStudies data={caseStudies} />}
          {caseError && <p className="lp-muted" role="status">Case studies could not be loaded.</p>}
          <RecentChecks />
        </main>
        <LandingFooter />
      </div>
    </>
  )
}
