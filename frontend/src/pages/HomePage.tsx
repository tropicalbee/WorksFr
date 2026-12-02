import { useEffect, useState } from 'react'
import { useLocation } from 'react-router'
import { SiteHeader } from '@/components/SiteHeader'
import { focusCheckInput } from '@/components/checkInput'
import { BentoCard } from '@/components/landing/BentoCard'
import { CaseStudies } from '@/components/landing/CaseStudies.tsx'
import { CaseStudyStats } from '@/components/landing/CaseStudyStats'
import { CheckForm } from '@/components/landing/CheckForm'
import { FixDiffVisual } from '@/components/landing/FixDiffVisual'
import { HeroHeadline } from '@/components/landing/HeroHeadline'
import { LandingFooter } from '@/components/landing/LandingFooter'
import { RealRunVisual } from '@/components/landing/RealRunVisual'
import { RecentChecks } from '@/components/landing/RecentChecks'
import { RunLogVisual } from '@/components/landing/RunLogVisual'
import { VersionDriftVisual } from '@/components/landing/VersionDriftVisual'
import { VideoFrameVisual } from '@/components/landing/VideoFrameVisual'
import { loadCaseStudies } from '@/components/landing/caseStudies'
import type { CaseStudyData } from '@/components/landing/caseStudies'
import { DotPattern } from '@/components/ui/dot-pattern'
import { GridPattern } from '@/components/ui/grid-pattern'
import { ShineBorder } from '@/components/ui/shine-border'
import '@/components/landing/landing.css'

const HEADLINE_LEAD = 'Check whether a coding tutorial'
const HEADLINE_TAILS = [
  "still runs with today's libraries",
  'in a Jupyter notebook still runs',
  'from a YouTube video still works',
  'on Stack Overflow still works',
]

export default function HomePage() {
  const { hash, state, key } = useLocation()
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

  useEffect(() => {
    if ((state as { focusCheck?: boolean } | null)?.focusCheck) focusCheckInput()
  }, [state, key])

  return (
    <>
      <SiteHeader />
      <div className="lp-page">
      <main>
        <div className="lp-hero">
          <div className="lp-hero-intro">
            <p className="lp-eyebrow">Tutorial check</p>
            <HeroHeadline lead={HEADLINE_LEAD} tails={HEADLINE_TAILS} />
            <p className="lp-sub">Paste a link or upload a notebook. WorksFr runs each step in a sandbox with today's libraries.</p>
            <p className="lp-pitch">ChatGPT tells you what it thinks will work. WorksFr shows you what actually ran today.</p>
          </div>
          <div className="lp-hero-visual lp-card lp-stage" data-in="true"><FixDiffVisual /></div>
          <div className="lp-hero-action">
            <CheckForm featured={caseStudies?.featured_examples} />
            {caseStudies && <CaseStudyStats data={caseStudies} />}
            {caseError && <p className="lp-muted" role="status">Case studies could not be loaded.</p>}
          </div>
        </div>
        <div className="lp-bento" id="how">
          <BentoCard
            className="lp-wide"
            title="A broken line gets a fix that runs clean"
            text="The old call is struck out and the replacement sits under it, but only after it has run."
            border={<ShineBorder />}
          >
            <FixDiffVisual />
          </BentoCard>
          <BentoCard
            className="lp-small"
            title="Old pins, today's versions"
            text="The version the tutorial used next to the one it was checked with."
          >
            <VersionDriftVisual />
          </BentoCard>
          <BentoCard
            className="lp-small"
            title="Every step runs in a sandbox"
            text="Steps run in order and each one is labelled. Tutorial code never touches your machine."
            texture={<DotPattern />}
          >
            <RunLogVisual />
          </BentoCard>
          <BentoCard
            className="lp-small"
            title="Code read from videos"
            text="For YouTube links, the code on screen is read from the frame and timed."
            texture={<GridPattern />}
          >
            <VideoFrameVisual />
          </BentoCard>
          <BentoCard
            className="lp-small"
            title="Only a real run decides"
            text="A proposed patch is a fix only after the sandbox run passes."
            texture={<DotPattern />}
          >
            <RealRunVisual />
          </BentoCard>
        </div>
        {caseStudies && <CaseStudies data={caseStudies} />}
        <RecentChecks />
      </main>
      <LandingFooter />
      </div>
    </>
  )
}
