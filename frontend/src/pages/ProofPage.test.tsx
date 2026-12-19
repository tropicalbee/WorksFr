// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { checkCache } from '@/lib/checkCache'
import caseStudies from '../../public/showcase/case-studies.json'
import checks from '../../public/showcase/index.json'
import ProofPage from './ProofPage'

vi.mock('@/api/checkSource', () => ({ isShowcase: true, loadRecentChecks: vi.fn(() => Promise.resolve(checks)) }))

let root: ReturnType<typeof createRoot> | undefined
const scrolled: string[] = []

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify(caseStudies)))))
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  checkCache.recent = null
  scrolled.length = 0
  Element.prototype.scrollIntoView = function scrollIntoView(this: Element) { scrolled.push(this.id) }
})

afterEach(() => {
  act(() => root?.unmount())
  vi.unstubAllGlobals()
})

it('renders the case studies and the recent checks', async () => {
  const host = document.createElement('div')
  document.body.append(host)
  const current = createRoot(host)
  root = current
  await act(async () => current.render(<MemoryRouter initialEntries={['/proof#recent']}><ProofPage /></MemoryRouter>))
  expect(host.querySelector('#case-studies h2')?.textContent).toBe('Case studies')
  expect(host.querySelector('#recent h2')?.textContent).toBe('Recent checks')
  expect(host.querySelectorAll('#case-studies tbody tr').length).toBe(caseStudies.tutorials.length)
  expect(scrolled).toContain('recent')
  expect(host.querySelector('footer')).not.toBeNull()
  expect(host.querySelector('header')).not.toBeNull()
})
