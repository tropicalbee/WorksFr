import { useId, useRef, useState, type KeyboardEvent } from 'react'
import { ArrowRight, Bookmark, ChevronDown, Copy, TriangleAlert } from 'lucide-react'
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
    <div className="lp-card try-setup" id="setup">
      <div className="try-head">
        <h3>Save it once</h3>
        <div className="try-pick">
          <span className="try-label" id={`${id}-browser`}>Your browser</span>
          <div className="try-seg" role="tablist" aria-labelledby={`${id}-browser`}>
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
      <p className="try-phone-note">Dragging needs a mouse, so on a phone or tablet use Copy link below.</p>
      <div id={panelId} role="tabpanel" aria-labelledby={`${id}-tab-${selected}`} tabIndex={-1}>
        <div className="try-cols try-drag-pane">
          <div>
            <h3>Drag the button onto your bar</h3>
            <p className="try-one">Drag the Send to WorksFr button onto your {bar}.</p>
            <ol className="try-ol">
              <li><span>Press <Shortcut letter="B" /> to show the {bar}.</span></li>
              <li><span>Press and hold the Send to WorksFr button, move it onto the {bar}, and let go.</span></li>
            </ol>
            <p className="try-drag-note">Dragging doesn't work, or you use a keyboard? Use Copy link below.</p>
          </div>
          <div>
            <div className="try-vis">
              <div className="try-dd">
                <a href="#setup" className="try-bookmark" draggable
                  ref={anchor => {
                    // React blocks javascript: href props. This locally generated URL is for dragging.
                    anchor?.setAttribute('href', link)
                  }}
                  onClick={event => event.preventDefault()}>
                  <Bookmark aria-hidden="true" />Send to WorksFr
                </a>
                <ArrowRight className="try-dim" aria-hidden="true" />
              </div>
              <div className="try-bar-mock" aria-hidden="true">
                <div className="try-url"><i /></div>
                <div className="try-marks">
                  <span>Docs</span><span>Mail</span>
                  <span className="try-hit"><Bookmark />Send to WorksFr</span>
                </div>
                <div className="try-preview-page"><b>tutorial page</b><br />stays where it is</div>
              </div>
            </div>
          </div>
        </div>

        <details className="try-copy-details" id="copy-link" open={copyOpen}
          onToggle={event => setCopyOpen(event.currentTarget.open)}>
          <summary>Dragging doesn't work? Copy the link instead<ChevronDown aria-hidden="true" /></summary>
          <div className="try-cols">
            <div>
              <h3>Copy the link into a new bookmark</h3>
              <p className="try-one">Click Copy link, create a new bookmark, and paste the link as its address.</p>
              <ol className="try-ol">
                <li><span>Click Copy link.</span></li>
                <li><span>Press <Shortcut letter="O" /> to open {manager}</span></li>
                <li><span>Name it Send to WorksFr, paste the link as the {field}, and select Save.</span></li>
              </ol>
            </div>
            <div>
              <div className="try-vis">
                <div className="try-linkbox">
                  <code>{link.slice(0, 52)}…</code>
                  <button type="button" className="lp-btn lp-btn-ghost try-btn-sm" onClick={() => void copy(link)}>
                    <Copy aria-hidden="true" />Copy link
                  </button>
                </div>
                <div className="try-status" aria-live="polite" data-copied={status === 'Copied'}>{status}</div>
              </div>
            </div>
          </div>
        </details>
      </div>
    </div>
  )
}

function ShowcaseSetupCard() {
  return (
    <div className="lp-card try-setup" id="setup">
      <div className="try-head">
        <h3>Save it once</h3>
      </div>
      <div className="try-cols">
        <div>
          <h3>Drag the button onto your bar</h3>
          <p className="try-one">Drag the Send to WorksFr button onto your bookmarks bar and let go.</p>
        </div>
        <div>
          <h3>Copy the link into a new bookmark</h3>
          <p className="try-one">Click Copy link, create a new bookmark, and paste the link as its address.</p>
        </div>
      </div>
      <p className="try-drag-note">The button and Copy link are on the /try page of your local WorksFr installation. The bookmarklet sends code to WorksFr running on your own computer, so it can’t be saved from here.</p>
    </div>
  )
}

export function BookmarkletSetup({ showcase, origin }: { showcase: boolean; origin: string }) {
  return (
    <section className="try-sec try-tail" id="bm" aria-labelledby="bm-h">
      <div className="try-sec-head">
        <h2 id="bm-h">Use a bookmarklet</h2>
        <p className="try-lede">Do this after WorksFr is running (step 6). A bookmarklet is a bookmark that runs a small program on the page you’re reading. This one sends the page’s code blocks to WorksFr.</p>
        <p className="try-warn"><TriangleAlert aria-hidden="true" /><span>Never drag the tutorial page itself. Only the Send to WorksFr button goes on your bar. The tutorial page stays where it is.</span></p>
      </div>
      {showcase ? <ShowcaseSetupCard /> : <SetupCard origin={origin} />}
      <div className="try-two" id="using">
        <article className="lp-card try-info">
          <h3>Using it</h3>
          <ol className="try-items">
            <li><b>Open a tutorial page</b><span>Click Send to WorksFr on your bar.</span></li>
            <li><b>WorksFr opens</b><span>A WorksFr tab opens with the page’s code blocks.</span></li>
            <li><b>Review the selection</b><span>Likely code is ticked, and skipped blocks sit in a collapsed row.</span></li>
            <li><b>Run when ready</b><span>Nothing runs until you click Check selected code.</span></li>
          </ol>
        </article>
        <article className="lp-card try-info">
          <h3>Troubleshooting</h3>
          <ul className="try-items try-dots">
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
