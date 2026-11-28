import { Fragment, useState, type ReactNode } from 'react'
import { Check } from 'lucide-react'
import { useCopyStatus } from './useCopyStatus'

function Signal({ label, children, code = true }: { label: string; children: string; code?: boolean }) {
  return (
    <p className="try-signal">
      <Check aria-hidden="true" /><span>{label}</span>
      {code ? <code>{children}</code> : <span className="try-signal-text">{children}</span>}
    </p>
  )
}

function Step({ number, title, commands = [], detail, beforeLast, children }: {
  number: number
  title: string
  commands?: string[]
  detail?: ReactNode
  beforeLast?: ReactNode
  children?: ReactNode
}) {
  const { copy, status } = useCopyStatus('Could not copy. Select the text and copy it manually.', 2200)
  const wide = number === 3 || number === 4
  return (
    <article className={`lp-card try-sc${wide ? ' try-full' : ''}`} id={`s${number}`}>
      <h3><i>{number}</i>{title}</h3>
      {detail}
      {commands.map((command, index) => (
        <Fragment key={command}>
          {index === commands.length - 1 && beforeLast}
          <div className="try-cmd">
            <pre><code>{command}</code></pre>
            <button type="button" className="lp-btn lp-btn-ghost try-btn-sm" aria-label={`Copy: ${command}`}
              onClick={() => void copy(command)}>Copy</button>
          </div>
        </Fragment>
      ))}
      {children}
      {commands.length > 0 && <div className="try-status" aria-live="polite" data-copied={status === 'Copied'}>{status}</div>}
    </article>
  )
}

function ProviderFields() {
  return <><code className="try-inline-code">LLM_&lt;NAME&gt;_API_KEY</code> and <code className="try-inline-code">LLM_&lt;NAME&gt;_MODEL</code></>
}

// Keep in sync with DOCKER_UNAVAILABLE and _MISSING_IMAGE in docker_sandbox.py,
// and skipped_reason for llm_unavailable in pipeline.py.
const dockerUnavailable = 'WorksFr needs Docker to run the code. Start Docker Desktop and try again.'
const missingImage = "The sandbox image isn't built yet. Run: docker build -t worksfr-sandbox sandbox/"
const repairsPaused = 'Repairs are paused because every AI provider is unavailable or rate limited. The check still labels steps.'

export function RunSetup() {
  const [unix, setUnix] = useState(() => /Mac|Linux/.test(navigator.userAgent))
  return (
    <section id="run" aria-labelledby="run-h">
      <div className="try-runhead">
        <div className="try-sec-head">
          <h2 id="run-h">Run WorksFr yourself</h2>
          <p className="try-lede">Six steps. You need Docker running and an API key for one provider.</p>
        </div>
        <div className="try-os-bar">
          <span id="try-os-label">Your system</span>
          <div className="try-seg" role="group" aria-labelledby="try-os-label">
            <button type="button" aria-pressed={!unix} onClick={() => setUnix(false)}>Windows PowerShell</button>
            <button type="button" aria-pressed={unix} onClick={() => setUnix(true)}>macOS or Linux</button>
          </div>
        </div>
      </div>

      <div className="try-grid2" id="steps">
        <Step number={1} title="What you need">
          <ul className="try-ul">
            <li>Docker Desktop, running</li><li>Python 3.12 or newer</li>
            <li>Node.js <code className="try-inline-code">^20.19.0</code> or <code className="try-inline-code">&gt;=22.12.0</code></li>
            <li>Git</li><li>An API key and a model name for NVIDIA, Groq, or Google Gemini</li>
          </ul>
        </Step>
        <Step number={2} title="Clone the repository" commands={['git clone https://github.com/tropicalbee/WorksFr.git', 'cd WorksFr']} />
        <Step number={3} title="Build the sandbox image" commands={['docker build -t worksfr-sandbox sandbox/']}
          detail={<p>The first build takes several minutes and the image is large.</p>} />
        <BackendStep unix={unix} />
        <Step number={5} title="Start the frontend in a second terminal" commands={['cd frontend', 'npm install', 'npm run dev']}>
          <Signal label="Vite prints">Local: http://localhost:5173/</Signal>
        </Step>
        <Step number={6} title="Check a tutorial">
          <p>Open <a className="try-link" href="http://localhost:5173">http://localhost:5173</a> and paste a tutorial link.</p>
          <Signal label="You will see" code={false}>each step labeled from a real sandbox run</Signal>
        </Step>
      </div>

      <article className="lp-card try-help" id="steps-help">
        <h3>If setup fails</h3>
        <ul className="try-items try-dots">
          <li><b>{dockerUnavailable}</b><span>Docker Desktop is not running. Start it, then check the tutorial again.</span></li>
          <li><b>{missingImage}</b><span>Step 3 did not finish or was skipped. Run that command from the repository folder.</span></li>
          <li><b>Port 8000 or 5173 is already in use</b><span>Another program holds the port. Stop it, then start the server again.</span></li>
          <li><b>{repairsPaused}</b><span>No provider is set up or reachable. Fill in <ProviderFields /> in <code className="try-inline-code">backend/.env</code>, then restart the backend.</span></li>
        </ul>
      </article>

      <div className="lp-card try-why" id="why">
        <h2>Why isn't there a live demo?</h2>
        <p>Tutorial code is untrusted, so WorksFr runs it in a Docker sandbox on your own machine, never on someone else's server. Running untrusted code for the public safely needs real infrastructure, so a hosted version is on the roadmap.</p>
        <p><a className="try-link" href="https://github.com/tropicalbee/WorksFr" target="_blank" rel="noopener noreferrer">WorksFr on GitHub</a></p>
      </div>
    </section>
  )
}

function BackendStep({ unix }: { unix: boolean }) {
  const commands = [
    'cd backend',
    'python -m venv .venv',
    unix ? 'source .venv/bin/activate' : String.raw`.venv\Scripts\Activate.ps1`,
    'pip install -r requirements.txt',
    unix ? 'cp .env.example .env' : 'Copy-Item .env.example .env',
    'uvicorn app.main:app --reload',
  ]
  return (
    <Step number={4} title="Start the backend" commands={commands}
      beforeLast={<p className="try-env-note">In <code className="try-inline-code">backend/.env</code>, fill in <ProviderFields /> for at least one provider.</p>}>
      <Signal label="The terminal ends with">Application startup complete.</Signal>
    </Step>
  )
}
