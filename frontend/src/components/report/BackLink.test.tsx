// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Link, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { BackLink } from './BackLink'

let root: ReturnType<typeof createRoot> | undefined

async function mount(entries: string[], index: number) {
  const host = document.createElement('div')
  document.body.append(host)
  const current = createRoot(host)
  root = current
  await act(async () => current.render(
    <MemoryRouter initialEntries={entries} initialIndex={index}>
      <Routes>
        <Route path="/" element={<Link to="/checks/one">Open</Link>} />
        <Route path="/checks/:id" element={<BackLink />} />
      </Routes>
    </MemoryRouter>,
  ))
  return host
}

beforeEach(() => vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true))

afterEach(() => {
  act(() => root?.unmount())
  document.body.replaceChildren()
  vi.unstubAllGlobals()
})

it('goes back to the page the visitor came from', async () => {
  const host = await mount(['/'], 0)
  await act(async () => host.querySelector('a')!.click())
  const back = host.querySelector('a.report-back') as HTMLAnchorElement
  expect(back.textContent).toBe('Back')
  await act(async () => back.click())
  expect(host.querySelector('a')?.textContent).toBe('Open')
})

it('links to the home page when the report was opened first', async () => {
  const host = await mount(['/checks/one'], 0)
  const back = host.querySelector('a.report-back') as HTMLAnchorElement
  expect(back.getAttribute('href')).toBe('/')
  await act(async () => back.click())
  expect(host.querySelector('a')?.textContent).toBe('Open')
})
