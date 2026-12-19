import { Link, useLocation, useNavigate } from 'react-router'
import type { MouseEvent } from 'react'
import { isShowcase } from '@/api/checkSource'
import { focusCheckInput } from '@/components/checkInput'
import './footer.css'

const REPO_URL = 'https://github.com/tropicalbee/WorksFr'
const READS = ['Web pages', 'Jupyter notebooks', 'GitHub READMEs', 'Stack Overflow answers', 'YouTube videos']
const SAFETY = ['Checks run locally in Docker, not on a shared server.', 'Tutorial code runs only in a container.', 'No network during runs.']

export function LandingFooter() {
  const navigate = useNavigate()
  const onHome = useLocation().pathname === '/'

  function startCheck(event: MouseEvent) {
    event.preventDefault()
    if (onHome && focusCheckInput()) return
    navigate('/', { state: { focusCheck: true } })
  }

  return (
    <footer className="lp-foot">
      <div className={isShowcase ? 'lp-foot-grid lp-foot-grid-compact' : 'lp-foot-grid'}>
        <div className="lp-foot-brand">
          <Link to="/" className="wordmark">WorksFr<span className="wordmark-period">.</span></Link>
          <p>Checks coding tutorials against today's libraries in a sandbox.</p>
        </div>
        <section aria-labelledby="foot-product">
          <h3 id="foot-product">Product</h3>
          <ul>
            {!isShowcase && <li><Link to="/#how">How it works</Link></li>}
            <li><Link to={isShowcase ? '/proof#recent' : '/#recent'}>Recent checks</Link></li>
            <li>{isShowcase ? <Link to="/try">Check a tutorial</Link> : <Link to="/" onClick={startCheck}>Check a tutorial</Link>}</li>
            <li><a href={REPO_URL} target="_blank" rel="noopener noreferrer">Source on GitHub</a></li>
          </ul>
        </section>
        {/* On the showcase the reads and safety notes live in the questions on the home page. */}
        {!isShowcase && (
          <>
          <section aria-labelledby="foot-reads">
            <h3 id="foot-reads">Reads</h3>
            <ul>{READS.map(item => <li key={item}>{item}</li>)}</ul>
          </section>
          <section aria-labelledby="foot-safety">
            <h3 id="foot-safety">Safety</h3>
            <ul>{SAFETY.map(item => <li key={item}>{item}</li>)}</ul>
          </section>
          </>
        )}
        <section aria-labelledby="foot-legal">
          <h3 id="foot-legal">Legal</h3>
          <ul>
            <li><Link to="/terms">Terms</Link></li>
            <li><Link to="/privacy">Privacy</Link></li>
            <li><Link to="/security">Security</Link></li>
          </ul>
        </section>
      </div>
      <p className="lp-foot-credit">Effects adapted from Magic UI and shadcn/ui.</p>
      <div className="lp-foot-base">
        <span>
          Built by{' '}
          <a href="https://github.com/tropicalbee" target="_blank" rel="noopener noreferrer">tropicalbee</a>
        </span>
        <span>Labels come from real sandbox runs, never from the model alone.</span>
      </div>
    </footer>
  )
}
