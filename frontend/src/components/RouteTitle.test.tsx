// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Link } from 'react-router'
import { expect, it, vi } from 'vitest'
import { RouteTitle } from './RouteTitle'
import site from '@/content/site.json'
import checks from '../../public/showcase/index.json'

it('updates the title when the route changes', () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  document.body.appendChild(host)
  const root = createRoot(host)
  act(() => root.render(<MemoryRouter initialEntries={['/']}><RouteTitle /><Link to="/privacy">Privacy</Link><Link to="/checks/unknown">Check</Link></MemoryRouter>))
  expect(document.title).toBe(site.home.title)
  act(() => host.querySelector('a')?.click())
  expect(document.title).toBe(site.privacy.title)
  act(() => host.querySelectorAll('a')[1].click())
  expect(document.title).toBe('Check report \u2014 unknown \u2014 WorksFr')
  act(() => root.unmount())
  vi.unstubAllGlobals()
})


it('uses the saved report title and consistent separators', () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const check = checks[0]
  const root = createRoot(document.createElement('div'))
  act(() => root.render(<MemoryRouter initialEntries={[`/checks/${check.id}`]}><RouteTitle /></MemoryRouter>))
  expect(document.title).toBe(`${check.title} \u2014 ${check.id} \u2014 WorksFr`)
  act(() => root.unmount())
  vi.unstubAllGlobals()
})
