// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { fetchCheckReport } from '@/api/checkSource'
import { checkCache } from '@/lib/checkCache'
import CheckPage from './CheckPage'

vi.mock('@/api/checkSource', () => ({ fetchCheckReport: vi.fn(), openCheckEvents: vi.fn() }))
vi.mock('@/components/SiteHeader', () => ({ SiteHeader: () => null }))
vi.mock('@/components/landing/LandingFooter', () => ({ LandingFooter: () => null }))

let root: ReturnType<typeof createRoot> | undefined

afterEach(() => {
  act(() => root?.unmount())
  checkCache.finished.clear()
  vi.unstubAllGlobals()
})

it.each([
  [200, 'WorksFr needs Docker to run the code. Start Docker Desktop and try again.'],
  [403, "This page's address isn't in CORS_ORIGINS in backend/.env. Add it and restart the backend."],
  [404, "This check doesn't exist. Start a new check."],
])('shows the backend message for HTTP %s', async (status, message) => {
  const report = {
    id: 'failed', status: 'failed', error: message, source: 'https://example.test/tutorial',
    source_kind: 'url', date_source: 'unknown', created_at: '2026-01-01T00:00:00Z',
  }
  vi.mocked(fetchCheckReport).mockResolvedValueOnce(
    Response.json(status === 200 ? report : { detail: message }, { status }),
  )
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  root = createRoot(host)
  await act(async () => root?.render(
    <MemoryRouter initialEntries={['/checks/failed']}>
      <Routes><Route path="/checks/:id" element={<CheckPage />} /></Routes>
    </MemoryRouter>,
  ))
  expect(host.textContent).toContain(message)
})
