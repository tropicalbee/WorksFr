// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, expect, it, vi } from 'vitest'
import App from './App'

vi.mock('@/components/SiteHeader', () => ({ SiteHeader: () => <header /> }))
vi.mock('@/components/landing/LandingFooter', () => ({ LandingFooter: () => <footer /> }))

let root: ReturnType<typeof createRoot>

afterEach(() => {
  act(() => root?.unmount())
  vi.unstubAllGlobals()
})

it('offers a home link in the unknown route main content', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  window.history.replaceState(null, '', '/missing-page')
  const host = document.createElement('div')
  root = createRoot(host)
  await act(async () => root.render(<App />))
  expect(host.querySelector('main a[href="/"]')?.textContent).toBe('Go home')
  expect(host.querySelector('header')).not.toBeNull()
  expect(host.querySelector('footer')).not.toBeNull()
})
