import { isShowcase } from '@/api/checkSource'
import { BookmarkletSetup } from '@/components/BookmarkletSetup'
import { SiteHeader } from '@/components/SiteHeader'
import { LandingFooter } from '@/components/landing/LandingFooter'
import { RunSetup } from '@/components/try/RunSetup'
import { TrySidebar } from '@/components/try/TrySidebar'
import { useSidebarOpen } from '@/components/try/useSidebarOpen'
import '@/components/landing/landing.css'
import '@/components/try/try.css'

export default function TryPage() {
  const { open, toggle } = useSidebarOpen()
  return (
    <>
      <SiteHeader />
      <div className="lp-page">
        <div className={open ? 'try-docs' : 'try-docs try-docs-collapsed'}>
          <TrySidebar showcase={isShowcase} open={open} onToggle={toggle} />
          <main id="main">
            <section className="try-hero">
              <h1>Try WorksFr</h1>
              <p className="try-sub">WorksFr runs on your own computer. Run it first, then add the bookmark.</p>
            </section>
            <nav className="try-chips" aria-label="Jump to">
              <a href="#run">Run it yourself</a><a href="#bm">Bookmarklet</a>
            </nav>
            <RunSetup />
            <BookmarkletSetup showcase={isShowcase} origin={window.location.origin} />
          </main>
        </div>
        <LandingFooter />
      </div>
    </>
  )
}
