import { lazy, Suspense, useEffect } from 'react'
import { BrowserRouter, Link, Route, Routes } from 'react-router'
import { SiteHeader } from '@/components/SiteHeader'
import { LandingFooter } from '@/components/landing/LandingFooter'
import '@/components/landing/landing.css'
import '@/components/legal.css'
import { ScrollToTop } from '@/components/ScrollToTop'
import { RouteTitle } from '@/components/RouteTitle'
import { isShowcase } from '@/api/checkSource'
import { Skeleton } from '@/components/ui/skeleton'
import { createPagePreloader, sharePageImport } from '@/lib/preloadPages'
import { useDelayedFlag } from '@/lib/useDelayedFlag'

const pageImports = {
  home: sharePageImport(() => import.meta.env.VITE_SHOWCASE === '1' ? import('./pages/ShowcaseHome') : import('./pages/HomePage')),
  check: sharePageImport(() => import('./pages/CheckPage')),
  terms: sharePageImport(() => import('./pages/TermsPage')),
  privacy: sharePageImport(() => import('./pages/PrivacyPage')),
  security: sharePageImport(() => import('./pages/SecurityPage')),
  try: sharePageImport(() => import('./pages/TryPage')),
  proof: import.meta.env.VITE_SHOWCASE === '1' ? sharePageImport(() => import('./pages/ProofPage')) : null,
  send: import.meta.env.VITE_SHOWCASE === '1' ? null : sharePageImport(() => import('./pages/SendPage')),
  preview: import.meta.env.DEV ? sharePageImport(() => import('./preview/ReportPreview')) : null,
}

const HomePage = lazy(pageImports.home)
const CheckPage = lazy(pageImports.check)
const TermsPage = lazy(pageImports.terms)
const PrivacyPage = lazy(pageImports.privacy)
const SecurityPage = lazy(pageImports.security)
const TryPage = lazy(pageImports.try)
const ProofPage = pageImports.proof && lazy(pageImports.proof)
const SendPage = pageImports.send && lazy(pageImports.send)
const ReportPreview = pageImports.preview && lazy(pageImports.preview)

const schedulePagePreload = createPagePreloader(Object.values(pageImports))

function PreloadPages() {
  useEffect(schedulePagePreload, [])
  return null
}

function PageSkeleton() {
  if (!useDelayedFlag(true)) return null
  return (
    <main className="mx-auto max-w-5xl space-y-4 px-6 py-8" aria-busy="true">
      <span className="sr-only">Loading</span>
      <div className="space-y-4" aria-hidden="true">
        <Skeleton className="mb-12 h-6 w-32" />
        <Skeleton className="h-10 w-2/3" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-4/5" />
        <Skeleton className="h-4 w-3/5" />
      </div>
    </main>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <ScrollToTop />
      <RouteTitle />
      {isShowcase && (
        <aside className="border-b border-border bg-card px-4 py-2 text-center text-sm">
          Showcase: saved reports from real checks.{' '}
          <Link to="/try" className="underline underline-offset-2">Run WorksFr yourself</Link> to check your own tutorial.
        </aside>
      )}
      <Suspense fallback={<PageSkeleton />}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/checks/:id" element={<CheckPage />} />
          <Route path="/terms" element={<TermsPage />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/security" element={<SecurityPage />} />
          <Route path="/try" element={<TryPage />} />
          {ProofPage && <Route path="/proof" element={<ProofPage />} />}
          {SendPage && <Route path="/send" element={<SendPage />} />}
          {ReportPreview && <Route path="/preview/report" element={<ReportPreview />} />}
          <Route
            path="*"
            element={
              <>
                <SiteHeader />
                <div className="lp-page">
                  <main className="legal">
                    <h1>Page unavailable</h1>
                    <p>This page is not available in this build.</p>
                    <Link to="/" className="underline underline-offset-2">Go home</Link>
                  </main>
                  <LandingFooter />
                </div>
              </>
            }
          />
        </Routes>
        <PreloadPages />
      </Suspense>
    </BrowserRouter>
  )
}
