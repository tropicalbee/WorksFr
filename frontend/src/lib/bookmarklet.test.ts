// @vitest-environment jsdom

import { runInNewContext } from 'node:vm'
import { describe, expect, it, vi } from 'vitest'
import {
  createBookmarklet, importSubmission, parseImport, readImportFragment, TRANSFER_LIMIT,
} from './bookmarklet'

const payload = {
  title: 'A tutorial', url: 'https://example.test/a', blocks: ['print(1)', '<b>code</b>'],
}
const fragment = (value: unknown) => '#' + encodeURIComponent(JSON.stringify(value))
const item = (text: string, kind = 'pre', inline = false, partial = false) => ({
  text, kind, inline, partial,
})
const v2 = { v: 2, title: payload.title, url: payload.url, items: [item('x = 1')] }

function runBookmarklet(markup: string, prepare?: () => void) {
  document.body.innerHTML = markup
  document.title = payload.title
  prepare?.()
  const open = vi.fn()
  const alert = vi.fn()
  const bookmark = createBookmarklet('http://localhost:5173')
  expect(bookmark).toMatch(/^javascript:/)
  runInNewContext(decodeURIComponent(new URL(bookmark).pathname), {
    document, location: { href: payload.url }, window: { open, alert },
  })
  return { open, alert }
}

function expectItems(markup: string, items: ReturnType<typeof item>[], prepare?: () => void) {
  const { open, alert } = runBookmarklet(markup, prepare)
  expect(open).toHaveBeenCalledExactlyOnceWith(
    'http://localhost:5173/send' + fragment({ ...v2, items }), '_blank', 'noopener,noreferrer',
  )
  expect(alert).not.toHaveBeenCalled()
}

describe('bookmarklet transfer', () => {
  it('parses a valid fragment and clears it while preserving the current history state', () => {
    const replaceState = vi.fn()
    const state = { key: 'abc', idx: 0 }
    expect(readImportFragment(
      { hash: fragment(payload), pathname: '/send', search: '?test=1' },
      { state, replaceState },
    )).toEqual({ payload })
    expect(replaceState).toHaveBeenCalledExactlyOnceWith(state, '', '/send?test=1')
  })

  it.each([
    { ...payload, url: 'javascript:alert(1)' },
    { ...payload, title: 123 },
    { ...payload, blocks: [5] },
    { ...payload, blocks: ['x'.repeat(100_001)] },
    { ...payload, blocks: ['  '] },
    { ...payload, extra: true },
  ])('rejects an invalid payload', (value) => {
    expect(parseImport(fragment(value))).toEqual({ error: 'invalid' })
  })

  it('rejects oversized fragments before decoding and clears malformed input', () => {
    expect(parseImport('#')).toEqual({ error: 'empty' })
    expect(parseImport('#' + 'x'.repeat(TRANSFER_LIMIT + 1))).toEqual({ error: 'oversized' })
    const replaceState = vi.fn()
    expect(readImportFragment(
      { hash: '#%ZZ', pathname: '/send', search: '' }, { state: null, replaceState },
    )).toEqual({ error: 'invalid' })
    expect(replaceState).toHaveBeenCalledExactlyOnceWith(null, '', '/send')
  })

  it('parses v2 items in order, including blank items', () => {
    const value = { ...v2, items: [...v2.items, item('', 'editor', false, true)] }
    expect(parseImport(fragment(value))).toEqual({ payload: value })
  })

  it.each([
    { ...v2, url: 'ftp://example.test/a' },
    { ...v2, v: 3 },
    { ...v2, items: [item('x', 'invalid')] },
    { ...v2, items: [{ ...item('x'), inline: 'true' }] },
    { ...v2, items: [{ text: 'x', kind: 'code' }] },
    { ...v2, items: [item('x'.repeat(100_001))] },
    { ...v2, items: Array.from({ length: 151 }, () => item('x')) },
  ])('rejects invalid v2 data', (value) => {
    expect(parseImport(fragment(value))).toEqual({ error: 'invalid' })
  })

  it('submits selected blocks only, using a safe Markdown fence', () => {
    expect(importSubmission({ ...payload, blocks: ['discard', 'print("```")', 'keep'] }, [1, 2]))
      .toEqual({
        title: payload.title, source_url: payload.url,
        code: '~~~\nprint("```")\n~~~\n\n```\nkeep\n```',
      })
  })

  it('evaluates the generated bookmarklet with nested and standalone code', () => {
    expectItems(
      '<code><div class="highlight"><pre>x = 1</pre></div></code>' +
      '<pre><code>a</code>\n<code>b</code></pre><code>&rarr;</code><code>c\nd</code>',
      [item('x = 1'), item('a\nb'), item('\u2192', 'code', true), item('c\nd', 'code')],
    )
  })

  it('collects editor lines and marks editors with virtualized lines partial', () => {
    expectItems(
      '<div class="cm-content"><div class="cm-line"><code>one</code></div>' +
      '<div class="cm-line"><br></div><div class="cm-line">three</div></div>' +
      '<div class="CodeMirror-code"><pre class="CodeMirror-line">four</pre></div>' +
      '<div class="view-lines"><div class="view-line">five</div></div>' +
      '<div class="ace_text-layer"><div class="ace_line">six</div></div>',
      [
        item('one\n\nthree', 'editor'), item('four', 'editor'),
        item('five', 'editor', false, true), item('six', 'editor', false, true),
      ],
    )
  })

  it('walks nested open shadow roots in document order', () => {
    expectItems('<pre>first</pre><div id="host"></div><pre>last</pre>', [
      item('first'), item('shadow'), item('nested', 'code', true), item('last'),
    ], () => {
      const shadow = document.querySelector('#host')!.attachShadow({ mode: 'open' })
      shadow.innerHTML = '<pre>shadow</pre><span></span>'
      shadow.querySelector('span')!.attachShadow({ mode: 'open' }).innerHTML = '<code>nested</code>'
    })
  })

  it.each([
    '<pre>' + '\u{1f600}'.repeat(20_000) + '</pre>',
    '<pre>' + 'x'.repeat(100_001) + '</pre>',
    '<pre>x</pre>'.repeat(151),
  ])('alerts on a transfer over a limit and opens nothing', (markup) => {
    const { open, alert } = runBookmarklet(markup)
    expect(alert).toHaveBeenCalledOnce()
    expect(open).not.toHaveBeenCalled()
  })
})
