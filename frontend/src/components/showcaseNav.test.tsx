// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LandingFooter } from '@/components/landing/LandingFooter'
import { SiteHeader } from './SiteHeader'

const flags = vi.hoisted(() => ({ showcase: true }))
vi.mock('@/api/checkSource', () => ({ get isShowcase() { return flags.showcase } }))

let root: ReturnType<typeof createRoot> | undefined

async function mount(path: string) {
  const host = document.createElement('div')
  document.body.append(host)
  const current = createRoot(host)
  root = current
  await act(async () => current.render(<MemoryRouter initialEntries={[path]}><SiteHeader /><LandingFooter /></MemoryRouter>))
  return host
}

const hrefs = (host: HTMLElement, selector: string) =>
  Array.from(host.querySelectorAll(selector)).map(a => [a.textContent?.trim(), a.getAttribute('href')])

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('scrollTo', () => {})
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  flags.showcase = true
})

afterEach(() => {
  act(() => root?.unmount())
  document.body.replaceChildren()
  vi.unstubAllGlobals()
})

it('points the showcase nav at the proof page and has no How it works link', async () => {
  const host = await mount('/')
  expect(hrefs(host, '.sh-desktop nav a')).toEqual([
    ['Case studies', '/proof#case-studies'],
    ['Recent checks', '/proof#recent'],
  ])
})

it('marks the current proof link and offers a way home on /proof', async () => {
  const host = await mount('/proof#recent')
  expect(hrefs(host, '.sh-desktop nav a')[0]).toEqual(['Home', '/'])
  const current = host.querySelector('.sh-desktop nav [aria-current="page"]')
  expect(current?.getAttribute('href')).toBe('/proof#recent')
})

it('drops the Reads and Safety columns from the showcase footer', async () => {
  const host = await mount('/')
  expect(Array.from(host.querySelectorAll('footer h3')).map(h => h.textContent)).toEqual(['Product', 'Legal'])
  expect(hrefs(host, 'footer a').find(([label]) => label === 'Recent checks')).toEqual(['Recent checks', '/proof#recent'])
  expect(hrefs(host, 'footer a').some(([label]) => label === 'How it works')).toBe(false)
})

it('keeps the local nav and footer as they were', async () => {
  flags.showcase = false
  const host = await mount('/')
  expect(hrefs(host, '.sh-desktop nav a')).toEqual([
    ['How it works', '/#how'],
    ['Case studies', '/#case-studies'],
    ['Recent checks', '/#recent'],
  ])
  expect(Array.from(host.querySelectorAll('footer h3')).map(h => h.textContent)).toEqual(['Product', 'Reads', 'Safety', 'Legal'])
})
