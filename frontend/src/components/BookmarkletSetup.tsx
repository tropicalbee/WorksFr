import { useId, useRef, useState, type KeyboardEvent } from 'react'
import { ArrowRight, Bookmark, ChevronDown, Copy, Lock, TriangleAlert } from 'lucide-react'
import { MockFrame } from '@/components/try/TerminalMock'
import { useCopyStatus } from '@/components/try/useCopyStatus'
import { createBookmarklet } from '@/lib/bookmarklet'

const chromium = {
  bar: 'bookmarks bar',
  manager: 'Bookmark Manager. Open the three-dot menu and choose Add new bookmark.',
  field: 'URL',
}
const browsers = [
  { name: 'Chrome', ...chromium },
  { name: 'Edge', bar: 'favorites bar', manager: 'Favorites. Choose Add favorite.', field: 'URL' },
  { name: 'Brave', ...chromium },
  { name: 'Firefox', bar: 'bookmarks toolbar', manager: 'the Library. Open Bookmarks Toolbar and choose New Bookmark.', field: 'location' },
]

function detectedBrowser() {
  if (/Firefox\//.test(navigator.userAgent)) return 3
  if (/Edg\//.test(navigator.userAgent)) return 1
  if ('brave' in navigator && navigator.brave) return 2
  return 0
}

function Shortcut({ letter }: { letter: 'B' | 'O' }) {
  return <><kbd>Ctrl</kbd>{' '}<kbd>Shift</kbd>{' '}<kbd>{letter}</kbd></>
}

function SetupCard({ origin }: { origin: string }) {
  const [selected, setSelected] = useState(detectedBrowser)
  const [copyOpen, setCopyOpen] = useState(() => window.matchMedia?.('(max-width: 900px)').matches ?? false)
  const tabs = useRef<(HTMLButtonElement | null)[]>([])
  const id = useId()
  const panelId = `${id}-panel`
  const link = createBookmarklet(origin)
  const { bar, manager, field } = browsers[selected]
  const { copy, status } = useCopyStatus('Could not copy the link. Try dragging it to your bookmarks bar.')

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = browsers.length - 1
    let next: number
    switch (event.key) {
      case 'ArrowLeft': next = index === 0 ? last : index - 1; break
      case 'ArrowRight': next = index === last ? 0 : index + 1; break
      case 'Home': next = 0; break
      case 'End': next = last; break
      default: return
    }
    event.preventDefault()
    setSelected(next)
    tabs.current[next]?.focus()
  }

  return (
    <div className="setup" id="setup">
      <div className="head">
        <h3>Save it once</h3>
        <div className="pick">
          <span className="l" id={`${id}-browser`}>Your browser</span>
          <div className="seg" role="tablist" aria-labelledby={`${id}-browser`}>
            {browsers.map(({ name }, index) => (
              <button
                type="button"
                key={name}
                id={`${id}-tab-${index}`}
                ref={node => { tabs.current[index] = node }}
                role="tab"
                aria-controls={panelId}
                aria-selected={index === selected}
                tabIndex={index === selected ? 0 : -1}
                onClick={() => setSelected(index)}
                onKeyDown={event => onKeyDown(event, index)}
              >{name}</button>
            ))}
          </div>
        </div>
      </div>
      <p className="phone-note">Dragging needs a mouse, so on a phone or tablet use Copy link below.</p>
      <div id={panelId} role="tabpanel" aria-labelledby={`${id}-tab-${selected}`} tabIndex={-1}>
        <div className="cols drag-pane">
          <div>
            <h3>Drag the button onto your bar</h3>
            <p className="one">Drag the Send to WorksFr button onto your {bar}.</p>
            <ol className="ol">
              <li><span>Press <Shortcut letter="B" /> to show the {bar}.</span></li>
              <li><span>Press and hold the Send to WorksFr button, move it onto the {bar}, and let go.</span></li>
            </ol>
            <p className="drag-note">Dragging doesn't work, or you use a keyboard? Use Copy link below.</p>
          </div>
          <div>
            <div className="vis">
              <div className="dd">
                <a href="#setup" className="bm" draggable
                  ref={anchor => {
                    // React blocks javascript: href props. This locally generated URL is for dragging.
                    anchor?.setAttribute('href', link)
                  }}
                  onClick={event => event.preventDefault()}>
                  <Bookmark className="i" aria-hidden="true" />Send to WorksFr
                </a>
                <ArrowRight className="i dim" aria-hidden="true" />
              </div>
              <div aria-hidden="true">
                <MockFrame title="docs.example.com/tutorial" lock={<Lock className="i" />}>
                  <div className="marks">
                    <span>Docs</span><span>Mail</span>
                    <span className="hit"><Bookmark className="i" />Send to WorksFr</span>
                  </div>
                  <div className="page"><b>tutorial page</b><br />stays where it is<div className="page-lines"><i /><i /></div></div>
                </MockFrame>
              </div>
            </div>
          </div>
        </div>

        <details className="copy-details" id="copy-link" open={copyOpen}
          onToggle={event => setCopyOpen(event.currentTarget.open)}>
          <summary>Dragging doesn't work? Copy the link instead<ChevronDown className="i" aria-hidden="true" /></summary>
          <div className="cols">
            <div>
              <h3>Copy the link into a new bookmark</h3>
              <p className="one">Click Copy link, create a new bookmark, and paste the link as its address.</p>
              <ol className="ol">
                <li><span>Click Copy link.</span></li>
                <li><span>Press <Shortcut letter="O" /> to open {manager}</span></li>
                <li><span>Name it Send to WorksFr, paste the link as the {field}, and select Save.</span></li>
              </ol>
            </div>
            <div>
              <div className="vis">
                <div className="linkbox">
                  <code>{link.slice(0, 52)}…</code>
                  <button type="button" className="try-btn try-btn-ghost btn-sm" onClick={() => void copy(link)}>
                    <Copy className="i" aria-hidden="true" />Copy link
                  </button>
                </div>
                <div className={status === 'Copied' ? 'try-status ok' : 'try-status'} aria-live="polite">{status}</div>
              </div>
            </div>
          </div>
        </details>
      </div>
    </div>
  )
}

export function BookmarkletSetup({ origin }: { origin: string }) {
  return (
    <section className="sec tail" id="bm" aria-labelledby="bm-h">
      <span id="bookmarklet" />
      <div className="sec-head">
        <h2 id="bm-h">Use a bookmarklet</h2>
        <p className="lede">Do this after WorksFr is running (step 6). A bookmarklet is a bookmark that runs a small program on the page you’re reading. This one sends the page’s code blocks to WorksFr.</p>
        <p className="warn"><TriangleAlert className="i" aria-hidden="true" /><span>Never drag the tutorial page itself. Only the Send to WorksFr button goes on your bar. The tutorial page stays where it is.</span></p>
      </div>
      <SetupCard origin={origin} />
      <div className="two" id="using">
        <article className="info">
          <h3>Using it</h3>
          <ol className="items">
            <li><b>Open a tutorial page</b><span>Click Send to WorksFr on your bar.</span></li>
            <li><b>WorksFr opens</b><span>A WorksFr tab opens with the page’s code blocks.</span></li>
            <li><b>Review the selection</b><span>Likely code is ticked, and skipped blocks sit in a collapsed row.</span></li>
            <li><b>Run when ready</b><span>Nothing runs until you click Check selected code.</span></li>
          </ol>
        </article>
        <article className="info">
          <h3>Troubleshooting</h3>
          <ul className="items dots">
            <li><b>Nothing happens</b><span>The browser may have blocked the new tab. Allow pop-ups for that site.</span></li>
            <li><b>Transfer limit alert</b><span>Copy fewer blocks and use Paste code. If the preview is open and the selection is too large, untick some blocks.</span></li>
            <li><b>After a WorksFr update</b><span>Save the bookmark again. The old one still works.</span></li>
            <li><b>Only on your computer</b><span>The bookmarklet only works with WorksFr running on your own computer.</span></li>
          </ul>
        </article>
      </div>
    </section>
  )
}
