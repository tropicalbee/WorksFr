import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import '@fontsource-variable/jetbrains-mono'
import './index.css'
import App from './App'
import { checkCache } from './lib/checkCache'
import type { RecentCheck } from './api/checkSource'
import type { CaseStudyData } from './components/landing/caseStudies'

const originalRoot = document.getElementById('root')!
const seedElement = document.getElementById('home-seed')
if (seedElement && window.location.pathname === '/') {
  const seed = JSON.parse(seedElement.textContent || '{}') as {
    caseStudies: CaseStudyData; checks: RecentCheck[]; loadedAt: number
  }
  checkCache.caseStudies = seed.caseStudies
  checkCache.recent = { status: 'ready', checks: seed.checks, loadedAt: seed.loadedAt }
}

// Keep the real server-rendered page visible while the lazy route becomes ready.
// React owns the replacement container, so its event handling survives the swap.
const prerendered = originalRoot.dataset.prerendered === 'home' && window.location.pathname === '/'
const root = prerendered ? document.createElement('div') : originalRoot
root.id = 'root'
if (prerendered) {
  const observer = new MutationObserver(() => {
    if (root.querySelector('main h1')) {
      originalRoot.replaceWith(root)
      observer.disconnect()
    }
  })
  observer.observe(root, { childList: true, subtree: true })
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
