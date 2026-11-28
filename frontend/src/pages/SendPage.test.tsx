// @vitest-environment jsdom

import { act, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BookmarkletSetup } from '@/components/BookmarkletSetup'
import SendPage, { SendPreview } from './SendPage'

vi.mock('@/components/SiteHeader', () => ({ SiteHeader: () => null }))
vi.mock('@/components/landing/LandingFooter', () => ({ LandingFooter: () => null }))

describe('bookmarklet setup', () => {
  it('offers a draggable link, copy button and manual setup locally', () => {
    const markup = renderToStaticMarkup(<BookmarkletSetup showcase={false} origin="http://localhost:5173" />)
    expect(markup).toContain('draggable="true"')
    expect(markup).toContain('Copy link')
    expect(markup).toContain('Set it up without dragging')
    expect(markup).toContain('bookmarks bar')
    expect(markup).toContain('Ctrl+Shift+B')
    expect(markup).toContain('The tutorial page stays where it is.')
    expect(markup).toContain('<ol')
    const doc = new DOMParser().parseFromString(markup, 'text/html')
    expect(doc.querySelector('summary')?.parentElement?.parentElement?.querySelector('button')?.textContent)
      .toBe('Copy link')
  })

  it('hides the bookmarklet on the showcase', () => {
    const markup = renderToStaticMarkup(<BookmarkletSetup showcase origin="https://showcase.test" />)
    expect(markup).toContain('a local WorksFr')
    expect(markup).not.toContain('draggable')
    expect(markup).not.toContain('Copy link')
  })
})

const legacy = { title: 'Tutorial', url: 'https://example.test/tutorial', blocks: ['a = 1', 'b = 2'] }
const items = legacy.blocks.map(text => ({ text, kind: 'pre', inline: false, partial: false }))
const current = { v: 2, title: legacy.title, url: legacy.url, items }
let root: ReturnType<typeof createRoot> | undefined

async function mount(payload: unknown) {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  window.history.replaceState(null, '', '/send#' + encodeURIComponent(JSON.stringify(payload)))
  const host = document.createElement('div')
  document.body.replaceChildren(host)
  root = createRoot(host)
  await act(async () => {
    root?.render(<StrictMode><MemoryRouter><SendPage /></MemoryRouter></StrictMode>)
  })
  return host
}

function ticks(host: HTMLElement) {
  return Array.from(host.querySelectorAll<HTMLInputElement>('input[type=checkbox]'), input => input.checked)
}

afterEach(async () => {
  if (root) await act(async () => root?.unmount())
  root = undefined
  vi.unstubAllGlobals()
})

it('shows a v1 import fully selected without requesting a preview', async () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  const host = await mount(legacy)
  expect(ticks(host)).toEqual([true, true])
  expect(host.querySelector('details')).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})

it('collapses skipped blocks and submits one when it is selected', async () => {
  let finish!: (response: Response) => void
  const fetch = vi.fn()
    .mockReturnValueOnce(new Promise<Response>(resolve => { finish = resolve }))
    .mockResolvedValueOnce(Response.json({ check_id: 'new-check' }))
  vi.stubGlobal('fetch', fetch)
  const host = await mount(current)
  expect(host.textContent).toContain('Cleaning the blocks')
  expect(fetch).toHaveBeenCalledExactlyOnceWith('/api/imports/preview', expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({ title: current.title, url: current.url, items }),
  }))
  await act(async () => finish(Response.json({ blocks: [
    { text: '42', kind: 'output', selected: false, note: 'looks like output' },
    { text: 'a = 1', kind: 'python', selected: true, note: null },
    { text: 'a = 1', kind: 'python', selected: false, note: 'repeat of the block above' },
  ] })))
  const main = host.querySelector<HTMLElement>('table[aria-label="Imported code blocks"]')!
  expect(ticks(main)).toEqual([true])
  expect(main.querySelector('input')?.getAttribute('aria-label')).toBe('Include block 2')
  expect(main.textContent).not.toContain('looks like output')
  const skipped = host.querySelector('details')!
  const summary = skipped.querySelector('summary')!
  expect(skipped.open).toBe(false)
  expect(summary.textContent).toContain('2 skipped blocks')
  await act(async () => summary.click())
  expect(skipped.open).toBe(true)
  expect(ticks(skipped)).toEqual([false, false])
  expect(skipped.textContent).toContain('looks like output')
  expect(skipped.textContent).toContain('repeat of the block above')
  await act(async () => skipped.querySelector<HTMLInputElement>('input[aria-label="Include block 1"]')?.click())
  expect(ticks(skipped)).toEqual([true, false])
  await act(async () => host.querySelector<HTMLButtonElement>('button[type=submit]')?.click())
  expect(fetch).toHaveBeenCalledTimes(2)
  expect(fetch).toHaveBeenLastCalledWith('/api/checks/code', expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({
      title: current.title, source_url: current.url, code: '```\n42\n```\n\n```\na = 1\n```',
    }),
  }))
})

it('omits the skipped row when the preview selects every block', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json({ blocks:
    items.map(({ text }) => ({ text, kind: 'python', selected: true, note: null })),
  })))
  const host = await mount(current)
  expect(ticks(host)).toEqual([true, true])
  expect(host.querySelector('details')).toBeNull()
})

it('shows the backend detail when submitting a check fails', async () => {
  const detail = 'The check worker could not start. Restart the backend and try again.'
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json({ detail }, { status: 503 })))
  const host = await mount(legacy)
  await act(async () => host.querySelector<HTMLButtonElement>('button[type=submit]')?.click())
  expect(host.querySelector('[role=alert]')?.textContent).toBe(detail)
})

it.each(['unreachable', 'error status'])('falls back to raw items when preview is %s', async (failure) => {
  const fetch = vi.fn()
  if (failure === 'unreachable') fetch.mockRejectedValueOnce(new Error('offline'))
  else fetch.mockResolvedValueOnce(new Response(null, { status: 503 }))
  vi.stubGlobal('fetch', fetch)
  const host = await mount(current)
  expect(ticks(host)).toEqual([true, true])
  expect(host.querySelector('details')).toBeNull()
  expect(Array.from(host.querySelectorAll('pre'), pre => pre.textContent)).toEqual(legacy.blocks)
  expect(host.textContent).toContain('Could not clean these blocks')
})

it('renders an opt-in table and keeps source and code as literal text', () => {
  const onCheck = vi.fn()
  const markup = renderToStaticMarkup(<SendPreview
    payload={{
      title: '<b>Tutorial</b>',
      url: 'https://example.test/?a=1&b=2',
      blocks: ['<script>doSomething()</script>', 'line1\nline2'],
    }}
    onCheck={onCheck}
  />)
  expect(markup).toContain('aria-label="Include block 1"')
  expect(markup).toContain('aria-label="Include block 2"')
  expect(markup).toContain('&lt;script&gt;doSomething()&lt;/script&gt;')
  expect(markup).toContain('&lt;b&gt;Tutorial&lt;/b&gt;')
  expect(markup).toContain('https://example.test/?a=1&amp;b=2')
  expect(markup).not.toContain('href=')
  expect(markup).toContain('Check selected code')
  expect(onCheck).not.toHaveBeenCalled()
})
