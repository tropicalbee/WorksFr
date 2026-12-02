import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { Box, KeyRound, ListOrdered } from 'lucide-react'
import { isShowcase } from '@/api/checkSource'
import { BookmarkletSetup } from '@/components/BookmarkletSetup'
import { SiteHeader } from '@/components/SiteHeader'
import { LandingFooter } from '@/components/landing/LandingFooter'
import { RunSetup } from '@/components/try/RunSetup'
import { TrySidebar } from '@/components/try/TrySidebar'
import { useSidebarOpen } from '@/components/try/useSidebarOpen'
import '@/components/landing/landing.css'
import '@/components/try/try.css'

const LOCAL_ORIGIN = 'http://localhost:5173'

export default function TryPage() {
  const { open, toggle } = useSidebarOpen()
  const { hash } = useLocation()
  useEffect(() => {
    if (hash === '#bookmarklet') document.getElementById('bookmarklet')?.scrollIntoView()
  }, [hash])
  return (
    <>
      <SiteHeader />
      <div className="lp-page">
        <div className="try-a3">
          <div className={open ? 'docs' : 'docs try-docs-collapsed'}>
            <TrySidebar open={open} onToggle={toggle} />
            <main id="main">
              <section className="try-hero" aria-labelledby="try-h">
                <p className="try-eyebrow">Run it yourself</p>
                <h1 id="try-h">Try WorksFr</h1>
                <p className="try-sub">WorksFr runs on your own computer. Run it first, then add the bookmark.</p>
                <ul className="try-count-row" aria-label="Setup facts">
                  <li><ListOrdered className="i" aria-hidden="true" />6 steps</li>
                  <li><Box className="i" aria-hidden="true" />Docker running</li>
                  <li><KeyRound className="i" aria-hidden="true" />an API key for one provider</li>
                </ul>
                <nav className="chips" aria-label="Jump to">
                  <a href="#run">Run it yourself</a><a href="#bm">Bookmarklet</a>
                </nav>
              </section>
              <RunSetup />
              <BookmarkletSetup origin={isShowcase ? LOCAL_ORIGIN : window.location.origin} />
            </main>
          </div>
        </div>
        <LandingFooter />
      </div>
    </>
  )
}
