import { useState } from 'react'
import { Bookmark } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { createBookmarklet } from '@/lib/bookmarklet'

export function BookmarkletSetup({ showcase, origin }: { showcase: boolean; origin: string }) {
  const [status, setStatus] = useState('')
  const link = showcase ? '' : createBookmarklet(origin)

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link)
      setStatus('Copied')
    } catch {
      setStatus('Could not copy the link. Try dragging it to your bookmarks bar.')
    }
  }

  return (
    <section id="bookmarklet" className="mt-8 rounded-lg border border-border bg-card p-5" aria-labelledby="bookmarklet-heading">
      <h2 id="bookmarklet-heading" className="!mt-0">Use a bookmarklet</h2>
      {showcase ? (
        <p>Use the bookmarklet with a local WorksFr installation. Open /try in your local copy to set it up.</p>
      ) : (
        <>
          <p>Save Send to WorksFr as a button in your bookmarks bar. The tutorial page stays where it is.</p>
          <p>In Chrome or Edge, press Ctrl+Shift+B to show or hide the bookmarks bar.</p>
          <ol className="mb-4 flex list-decimal flex-wrap gap-x-8 pl-5 text-sm">
            <li>Drag the Send to WorksFr button to your bookmarks bar</li>
            <li>Open your tutorial</li>
            <li>Click Send to WorksFr in your bookmarks bar</li>
          </ol>
          <div className="flex flex-wrap items-center gap-3">
            <a
              href="#bookmarklet"
              draggable
              className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-1 text-sm"
              ref={anchor => {
                // React blocks javascript: href props. This locally generated URL is for dragging.
                anchor?.setAttribute('href', link)
              }}
              onClick={event => event.preventDefault()}
            >
              <Bookmark aria-hidden="true" />Send to WorksFr
            </a>
          </div>
          <div className="mt-4 flex flex-wrap items-start gap-3">
            <details className="text-sm">
              <summary className="cursor-pointer">Set it up without dragging</summary>
              <ol className="mt-2 list-decimal pl-5">
                <li>Copy the link.</li>
                <li>Create a bookmark named Send to WorksFr in your bookmarks bar.</li>
                <li>Edit the bookmark and paste the link into its address field.</li>
              </ol>
            </details>
            <Button type="button" variant="outline" size="sm" onClick={() => void copyLink()}>Copy link</Button>
            <span className="metadata" aria-live="polite">{status}</span>
          </div>
          <p className="metadata !mb-0 !mt-4">The tutorial code goes to WorksFr on your machine. Nothing runs until you click Check.</p>
        </>
      )}
    </section>
  )
}
