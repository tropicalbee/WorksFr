// @vitest-environment jsdom
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import cases from '../../public/showcase/case-studies.json'
import type { RecentCheck } from '@/api/checkSource'
import { checkCache } from '@/lib/checkCache'
import HomePage from './HomePage'

afterEach(() => {
  checkCache.caseStudies = null
  checkCache.recent = null
  vi.unstubAllGlobals()
})

it('renders seeded case studies and recent checks before browser effects', () => {
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  checkCache.caseStudies = {
    ...cases, tutorial_totals: { ...cases.tutorial_totals, count: 27, cant_verify_steps: 83 },
    mcp_agent: { ...cases.mcp_agent, replacement_check_ids: [cases.mcp_agent.replacement_check_ids[0], cases.mcp_agent.replacement_check_ids[1]] },
  }
  const check: RecentCheck = {
    id: 'seeded', source: 'Pasted code', source_kind: 'paste', status: 'done',
    created_at: '2026-12-03T00:00:00Z', date_source: 'unknown', title: 'Seeded recent report',
  }
  checkCache.recent = { status: 'ready', checks: [check], loadedAt: Date.parse(check.created_at) }
  const html = renderToStaticMarkup(<MemoryRouter><HomePage /></MemoryRouter>)
  expect(html).toContain('We ran 27 real tutorials')
  expect(html).toContain('83 steps could not be checked')
  expect(html).toContain(cases.tutorials[0].title)
  expect(html).toContain('Seeded recent report')
})
