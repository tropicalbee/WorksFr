import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CornerDownRight, X } from 'lucide-react'
import { Link } from 'react-router'
import { StatusLabel } from '@/components/report/StatusLabel'
import type { DiffLine } from '@/lib/diff'
import { HERO_CHECK_ID } from './sceneIds'
import { useHeroScreen } from './heroScreen'
import type { HeroScreen } from './heroScreen'
import { useMediaQuery, useReducedMotion, useScreenFit } from './sceneHooks'
import './scene.css'

function CodeLine({ line }: { line: DiffLine }) {
  const kind = line.kind === 'removed' ? 'lp-rp-rm' : line.kind === 'added' ? 'lp-rp-ad' : 'c'
  const row = (
    <div className={`lp-rp-l ${kind}`}>
      <i>{line.kind === 'added' ? line.newLine : line.oldLine}</i>
      <em>
        {line.kind === 'removed' && <X aria-hidden="true" />}
        {line.kind === 'added' && <CornerDownRight aria-hidden="true" />}
      </em>
      <code>{line.text || ' '}</code>
    </div>
  )
  return line.kind === 'added' ? <div data-from="2">{row}</div> : row
}

function DesktopScreen({ screen }: { screen: HeroScreen }) {
  return (
    <div className="lp-sc-canvas">
      <div className="lp-rp">
        <div className="lp-rp-bar"><b>WorksFr.</b><span>{screen.title}</span>{screen.library && <span>{screen.library}</span>}</div>
        <div className="lp-rp-meta">
          <strong>Step {screen.stepNumber}</strong>
          {screen.label && <span className="lp-rp-lab"><StatusLabel status={screen.label} /></span>}
          <span>{screen.kind}</span>
        </div>
        <div className="lp-rp-body">
          <div className="lp-rp-code">{screen.lines.map((line, index) => <CodeLine line={line} key={index} />)}</div>
          {screen.reason && <p className="lp-rp-err"><X aria-hidden="true" />{screen.reason}</p>}
          {screen.why && <div data-from="2"><p className="lp-rp-h">What changed</p><p className="lp-rp-why">{screen.why}</p></div>}
          <div data-from="3">
            <p className="lp-rp-ok"><CornerDownRight aria-hidden="true" />{screen.ran}</p>
            {screen.output && <div className="lp-rp-out">{screen.output}</div>}
          </div>
        </div>
      </div>
    </div>
  )
}

// The same screen at the end of the camera push, sharp, for the panel of the scroll scene.
export function FixScreen({ screen }: { screen: HeroScreen }) {
  return <div className="lp-sc" data-beat="3" data-ui><DesktopScreen screen={screen} /></div>
}

function MiniScreen({ screen }: { screen: HeroScreen }) {
  const removed = screen.lines.find(line => line.kind === 'removed')
  const added = screen.lines.find(line => line.kind === 'added')
  return (
    <div className="lp-mini">
      <p className="lp-mini-top">Step {screen.stepNumber} {screen.label && <span><StatusLabel status={screen.label} /></span>}</p>
      <div className="lp-rp-code">
        {removed && <CodeLine line={removed} />}
        {added && <CodeLine line={{ ...added, newLine: removed?.oldLine ?? added.newLine }} />}
      </div>
      <p className="lp-rp-ok"><CornerDownRight aria-hidden="true" />{screen.ran}</p>
    </div>
  )
}

const BEAT_MS = 900

// rest: the screen stays on the broken step, because the scroll scene plays the fix.
export function HeroScene({ rest = false }: { rest?: boolean }) {
  const phone = useMediaQuery('(width <= 760px)')
  const reduced = useReducedMotion()
  const screen = useHeroScreen()
  const loaded = screen !== null
  const [tick, setTick] = useState(0)
  const beat = reduced ? 3 : rest ? 1 : tick + 1
  const screenRef = useRef<HTMLDivElement>(null)
  const stillRef = useRef<HTMLDivElement>(null)
  useScreenFit(screenRef, '.lp-sc-canvas, .lp-mini', `${phone}:${loaded}`)
  useScreenFit(stillRef, '.lp-sc-canvas', `${phone}:${loaded}:${rest}`)

  useEffect(() => {
    if (!loaded || reduced || rest) return
    const second = window.setTimeout(() => setTick(1), BEAT_MS)
    const third = window.setTimeout(() => setTick(2), BEAT_MS * 2)
    return () => { window.clearTimeout(second); window.clearTimeout(third) }
  }, [loaded, reduced, rest])

  return (
    <section className="lp-hs" aria-labelledby="lp-hs-h">
      <div className="lp-hs-frame">
        <div className={`lp-hs-stage ${phone ? 'lp-hs-stage-m' : 'lp-hs-stage-d'}`}>
          {phone
            ? <img className="lp-hs-photo" src="/scenes/hero-desk-phone.webp" width={941} height={1672} alt="" fetchPriority="high" loading="eager" decoding="async" />
            : <img className="lp-hs-photo" src="/scenes/hero-desk.webp" width={1672} height={941} alt="" fetchPriority="high" loading="eager" decoding="async" />}
          <div className="lp-hs-screen" ref={screenRef}>
            {screen && (
              <div className="lp-sc" data-beat={beat} data-ui>
                {phone ? <MiniScreen screen={screen} /> : <DesktopScreen screen={screen} />}
              </div>
            )}
          </div>
        </div>
        <div className="lp-hs-copy">
          <h1 id="lp-hs-h">Does this tutorial still run?</h1>
          <p>WorksFr runs every step with today's libraries, then shows the fix that actually ran.</p>
        </div>
        <div className="lp-hs-act">
          <Link className="lp-hs-btn lp-hs-btn-main" to={`/checks/${HERO_CHECK_ID}#step-52`}>Watch one get fixed <ArrowRight aria-hidden="true" /></Link>
          <Link className="lp-hs-btn lp-hs-btn-ghost" to="/try">Check your own</Link>
        </div>
      </div>
      {/* The frame's camera animation can draw its small text at the wrong scale, so the resting screen is a copy outside it. */}
      {rest && !phone && (
        <div className="lp-hs-screen lp-hs-still" ref={stillRef} aria-hidden="true">
          {screen && <div className="lp-sc" data-beat={1}><DesktopScreen screen={screen} /></div>}
        </div>
      )}
    </section>
  )
}
