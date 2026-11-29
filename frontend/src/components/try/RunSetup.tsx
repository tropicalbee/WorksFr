import { useState, type ReactNode } from 'react'
import { Box, Check, Code, GitBranch, Hexagon, KeyRound, Link2, Lock } from 'lucide-react'
import { MockFrame, TerminalMock } from './TerminalMock'
import { useCopyStatus } from './useCopyStatus'

function Signal({ label, children }: { label: string; children: string }) {
  return (
    <p className="signal">
      <Check className="i" aria-hidden="true" /><span>{label}</span>
      <span className="signal-text">{children}</span>
    </p>
  )
}

function Step({ number, title, lede, note, visual }: {
  number: number
  title: string
  lede?: ReactNode
  note?: ReactNode
  visual: ReactNode
}) {
  return (
    <article className="cols try-step-entry" id={`s${number}`}>
      <div>
        <span className="try-step-anchor">Step {number}</span>
        <h3>{title}</h3>
        {lede}
        {note}
      </div>
      {visual}
    </article>
  )
}

function CommandStep({ number, title, lede, note, unix, commands, output }: {
  number: number
  title: string
  lede?: ReactNode
  note?: ReactNode
  unix: boolean
  commands: string[]
  output?: ReactNode
}) {
  const { copy, status } = useCopyStatus('Could not copy. Select the text and copy it manually.', 2200)
  return (
    <Step number={number} title={title} lede={lede} note={note}
      visual={
        <div>
          <TerminalMock step={number} unix={unix} commands={commands} onCopy={copy} output={output} />
          <div className={status === 'Copied' ? 'try-status ok' : 'try-status'} aria-live="polite">{status}</div>
        </div>
      } />
  )
}

function ProviderFields() {
  return <><code className="i">LLM_&lt;NAME&gt;_API_KEY</code> and <code className="i">LLM_&lt;NAME&gt;_MODEL</code></>
}

// Keep in sync with DOCKER_UNAVAILABLE and _MISSING_IMAGE in docker_sandbox.py,
// and skipped_reason for llm_unavailable in pipeline.py.
const dockerUnavailable = 'WorksFr needs Docker to run the code. Start Docker Desktop and try again.'
const missingImage = "The sandbox image isn't built yet. Run: docker build -t worksfr-sandbox sandbox/"
const repairsPaused = 'Repairs are paused because every AI provider is unavailable or rate limited. The check still labels steps.'

export function RunSetup() {
  const [unix, setUnix] = useState(() => /Mac|Linux/.test(navigator.userAgent))
  const backend = [
    'cd backend',
    'python -m venv .venv',
    unix ? 'source .venv/bin/activate' : String.raw`.venv\Scripts\Activate.ps1`,
    'pip install -r requirements.txt',
    unix ? 'cp .env.example .env' : 'Copy-Item .env.example .env',
    'uvicorn app.main:app --reload',
  ]
  return (
    <section id="run" aria-labelledby="run-h">
      <div className="runhead">
        <h2 id="run-h">Run WorksFr yourself</h2>
        <div className="pick">
          <span id="os-l">Your system</span>
          <div className="seg" role="group" aria-labelledby="os-l">
            <button type="button" aria-pressed={!unix} onClick={() => setUnix(false)}>Windows PowerShell</button>
            <button type="button" aria-pressed={unix} onClick={() => setUnix(true)}>macOS or Linux</button>
          </div>
        </div>
      </div>

      <div id="steps">
        <Step number={1} title="What you need" visual={
          <div>
            <MockFrame title="Checklist">
              <ul className="page checklist">
                <li><Box className="i" aria-hidden="true" /><span>Docker Desktop, running</span></li>
                <li><Code className="i" aria-hidden="true" /><span>Python 3.12 or newer</span></li>
                <li><Hexagon className="i" aria-hidden="true" /><span>Node.js <code className="i">^20.19.0</code> or <code className="i">&gt;=22.12.0</code></span></li>
                <li><GitBranch className="i" aria-hidden="true" /><span>Git</span></li>
                <li><KeyRound className="i" aria-hidden="true" /><span>An API key and a model name for NVIDIA, Groq, or Google Gemini</span></li>
              </ul>
            </MockFrame>
          </div>
        } />
        <CommandStep number={2} title="Clone the repository" unix={unix}
          commands={['git clone https://github.com/tropicalbee/WorksFr.git', 'cd WorksFr']} />
        <CommandStep number={3} title="Build the sandbox image" unix={unix}
          lede={<p className="one">The first build takes several minutes and the image is large.</p>}
          commands={['docker build -t worksfr-sandbox sandbox/']} />
        <CommandStep number={4} title="Start the backend" unix={unix} commands={backend}
          note={<p className="env-note">In <code className="i">backend/.env</code>, fill in <ProviderFields /> for at least one provider.</p>}
          output={<>The terminal ends with <code>Application startup complete.</code></>} />
        <CommandStep number={5} title="Start the frontend in a second terminal" unix={unix}
          commands={['cd frontend', 'npm install', 'npm run dev']}
          output={<>Vite prints <code>Local: http://localhost:5173/</code></>} />
        <Step number={6} title="Check a tutorial"
          lede={<p className="one">Open <a className="link" href="http://localhost:5173">http://localhost:5173</a> and paste a tutorial link.</p>}
          note={<Signal label="You will see">each step labeled from a real sandbox run</Signal>}
          visual={
            <div aria-hidden="true">
              <MockFrame title="localhost:5173" lock={<Lock className="i" aria-hidden="true" />}>
                <div className="page">
                  <div className="preview-url"><Link2 className="i" aria-hidden="true" /><span>Paste a tutorial, notebook, Stack Overflow or YouTube link</span></div>
                  <div className="preview-actions"><span className="try-btn preview-check">Check</span></div>
                </div>
              </MockFrame>
            </div>
          } />
      </div>

      <article className="help" id="steps-help">
        <h2>If setup fails</h2>
        <ul className="items dots">
          <li><b>{dockerUnavailable}</b><span>Docker Desktop is not running. Start it, then check the tutorial again.</span></li>
          <li><b>{missingImage}</b><span>Step 3 did not finish or was skipped. Run that command from the repository folder.</span></li>
          <li><b>Port 8000 or 5173 is already in use</b><span>Another program holds the port. Stop it, then start the server again.</span></li>
          <li><b>{repairsPaused}</b><span>No provider is set up or reachable. Fill in <ProviderFields /> in <code className="i">backend/.env</code>, then restart the backend.</span></li>
        </ul>
      </article>

      <div className="why" id="why">
        <h2>Why isn't there a live demo?</h2>
        <p>Tutorial code is untrusted, so WorksFr runs it in a Docker sandbox on your own machine, never on someone else's server. Running untrusted code for the public safely needs real infrastructure, so a hosted version is on the roadmap.</p>
        <p><a className="link" href="https://github.com/tropicalbee/WorksFr" target="_blank" rel="noopener noreferrer">WorksFr on GitHub</a></p>
      </div>
    </section>
  )
}
