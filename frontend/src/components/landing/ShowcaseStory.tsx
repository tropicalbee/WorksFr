import { useRef } from 'react'
import type { CSSProperties } from 'react'
import { CornerDownRight, X } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { EndFrame, EndReport } from './EndScene'
import { FixScreen, HeroScene } from './HeroScene'
import { BENCH_SUMMARY_URL, percent, share, useBench } from './bench'
import type { Bench } from './bench'
import { useEndReport } from './endReport'
import { useHeroScreen } from './heroScreen'
import type { HeroScreen } from './heroScreen'
import { useMediaQuery, useStoryFit, useStoryLive } from './sceneHooks'
import { diffRuns, useSnippetExample } from './snippetExample'
import type { SnippetExample } from './snippetExample'
import './story.css'

const FIX_HEADING = 'One line broke. One line fixed it.'
const COMPARE_HEADING = 'A chatbot guesses. WorksFr checks.'

type Fix = { before: string; after: string }

// The old and the replacement line of the hero step, from the saved report.
function fixLines(screen: HeroScreen | null): Fix | null {
  const before = screen?.lines.find(line => line.kind === 'removed')?.text.trim()
  const after = screen?.lines.find(line => line.kind === 'added')?.text.trim()
  return before && after ? { before, after } : null
}

// One line of code with what differs from the other line underlined.
function Code({ line, other }: { line: string; other: string }) {
  return diffRuns(line, other).map((run, index) => run.changed ? <b key={index}>{run.text}</b> : run.text)
}

function Bars({ bench }: { bench: Bench }) {
  return (
    <>
      <p className="lp-share" style={{ '--v': share(bench.plain_fixed, bench.broken) } as CSSProperties}>
        <span>One try from an LLM</span><i /><b>{percent(bench.plain_fixed, bench.broken)}%</b>
      </p>
      <p className="lp-share is-us" style={{ '--v': share(bench.worksfr_fixed, bench.broken) } as CSSProperties}>
        <span>WorksFr</span><i /><b>{percent(bench.worksfr_fixed, bench.broken)}%</b>
      </p>
    </>
  )
}

function ComparisonScreen({ bench, example }: { bench: Bench; example: SnippetExample }) {
  return (
    <div className="lp-cv" data-ui>
      <p className="lp-cbar">
        <b>WorksFr.</b>
        <span>{example.library ? `${example.library} removed the ${example.argument} argument` : 'The library no longer accepts this call'}</span>
        <span>AI-written code test</span>
      </p>
      <div className="lp-cgrid">
        <div className="lp-ccol lp-bad">
          <p className="lp-cwho">An AI model, from memory<span>{example.test}</span></p>
          <div data-c="1">
            <p className="lp-ccode"><Code line={example.before} other={example.after} /></p>
            <p className="lp-cres"><X aria-hidden="true" />{example.error}</p>
          </div>
        </div>
        <div className="lp-ccol lp-good">
          <p className="lp-cwho">WorksFr<span>runs every fix before showing it</span></p>
          <div data-c="2">
            <p className="lp-ccode"><Code line={example.after} other={example.before} /></p>
            <p className="lp-cres"><CornerDownRight aria-hidden="true" />Ran in the sandbox without an error.</p>
          </div>
        </div>
      </div>
      <div className="lp-shares" data-c="3"><Bars bench={bench} /></div>
      <p className="lp-cfoot" data-c="3">
        <span>Share of {bench.broken} broken steps whose replacement ran clean, from {bench.tutorials} tutorials, same sandbox.</span>
        <a href={BENCH_SUMMARY_URL}>How we measured</a>
      </p>
    </div>
  )
}

function PhoneStack({ screen, fix, bench, example }: {
  screen: HeroScreen | null; fix: Fix | null; bench: Bench | null; example: SnippetExample | null
}) {
  return (
    <div className="lp-mm">
      <section className="lp-mm-sec" aria-labelledby="lp-mm-fix-h">
        <h2 id="lp-mm-fix-h">{FIX_HEADING}</h2>
        <p className="lp-mm-lede">pandas 3 no longer averages text columns, so this line from freeCodeCamp's pandas guide fails today.</p>
        {screen && fix && (
          <div className="lp-mm-cards">
            <Card className="gap-4 py-5">
              <CardHeader className="flex items-center justify-between gap-3 px-5">
                <CardTitle className="lp-mm-title">Step {screen.stepNumber}</CardTitle>
                {screen.library && <Badge variant="outline">{screen.library}</Badge>}
              </CardHeader>
              <CardContent className="px-5">
                <div className="lp-mm-code"><span className="lp-mm-old">{fix.before}</span><span className="lp-mm-new">{fix.after}</span></div>
              </CardContent>
              <CardContent className="px-5">
                <p className="lp-mm-note ok"><CornerDownRight aria-hidden="true" />{screen.ran}</p>
              </CardContent>
            </Card>
          </div>
        )}
      </section>
      <section className="lp-mm-sec" aria-labelledby="lp-mm-cmp-h">
        <h2 id="lp-mm-cmp-h">{COMPARE_HEADING}</h2>
        {bench && example && (
          <>
            <p className="lp-mm-lede">An AI model wrote this from memory. {example.library || 'The library'} no longer accepts it.</p>
            <div className="lp-mm-cards">
              <Card className="gap-4 py-5">
                <CardHeader className="flex items-center justify-between gap-3 px-5">
                  <CardTitle className="lp-mm-title">An AI model</CardTitle>
                  <Badge variant="secondary">from memory</Badge>
                </CardHeader>
                <CardContent className="px-5">
                  <p className="lp-mm-sub">{example.test}</p>
                </CardContent>
                <CardContent className="px-5">
                  <div className="lp-mm-code"><span>{example.before}</span></div>
                </CardContent>
                <CardContent className="px-5">
                  <p className="lp-mm-note bad"><X aria-hidden="true" />{example.error}</p>
                </CardContent>
              </Card>
              <Card className="gap-4 py-5">
                <CardHeader className="flex items-center justify-between gap-3 px-5">
                  <CardTitle className="lp-mm-title">WorksFr</CardTitle>
                  <Badge>runs every fix</Badge>
                </CardHeader>
                <CardContent className="px-5">
                  <div className="lp-mm-code"><span className="lp-mm-new">{example.after}</span></div>
                </CardContent>
                <CardContent className="px-5">
                  <p className="lp-mm-note ok"><CornerDownRight aria-hidden="true" />Ran in the sandbox without an error.</p>
                </CardContent>
              </Card>
            </div>
            <div className="lp-mm-shares"><Bars bench={bench} /></div>
            <p className="lp-mm-lede">Share of {bench.broken} broken steps whose replacement ran clean, from {bench.tutorials} tutorials, same sandbox.</p>
            <a className="lp-mm-link" href={BENCH_SUMMARY_URL}>How we measured</a>
          </>
        )}
      </section>
    </div>
  )
}

// One scroll scene on wide screens: the camera pushes into the hero monitor, the screen becomes the page
// (the fix, then the comparison) and the view pulls back onto the night desk. Elsewhere the same parts
// stack as a still composition, or as cards on a phone.
export function ShowcaseStory() {
  const live = useStoryLive()
  const phone = useMediaQuery('(width <= 760px)')
  const track = useRef<HTMLElement>(null)
  useStoryFit(track, live)
  const screen = useHeroScreen()
  const endReport = useEndReport()
  const bench = useBench()
  const example = useSnippetExample()
  const fix = fixLines(screen)

  return (
    <section id="how" ref={track} className={live ? 'lp-story lp-story-live' : 'lp-story'} aria-label="One broken step, fixed">
      <div className="lp-story-stage">
        <HeroScene rest={live} />
        {phone ? <PhoneStack screen={screen} fix={fix} bench={bench} example={example} /> : (
          <div className="lp-panel">
            <h2 className="lp-story-h">{FIX_HEADING}</h2>
            <div className="lp-scr lp-fix">{screen && <FixScreen screen={screen} />}</div>
            <h2 className="lp-story-h">{COMPARE_HEADING}</h2>
            <div className="lp-scr lp-cmp">{bench && example && <ComparisonScreen bench={bench} example={example} />}</div>
          </div>
        )}
        {/* in the live scene the night monitor stays dark: the sharp end screen above it lands on it */}
        <div className="lp-night"><EndFrame report={live ? null : endReport} /></div>
        {live && <div className="lp-end-layer"><div className="lp-scr lp-scr-end">{endReport && <EndReport report={endReport} />}</div></div>}
      </div>
    </section>
  )
}
