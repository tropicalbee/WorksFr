import type { components } from '@/api/schema'

export const TRANSFER_LIMIT = 200_000
const TITLE_LIMIT = 512
const URL_LIMIT = 2048
const BLOCK_LIMIT = 100_000
const BLOCK_COUNT_LIMIT = 150

export type LegacyImportPayload = { title: string; url: string; blocks: string[] }
type ImportItem = Required<components['schemas']['ImportItem']>
export type CollectedImportPayload = { v: 2; title: string; url: string; items: ImportItem[] }
export type ImportPayload = LegacyImportPayload | CollectedImportPayload
export type ImportResult =
  | { payload: ImportPayload }
  | { error: 'empty' | 'invalid' | 'oversized' }

function isSourceUrl(value: unknown): value is string {
  if (typeof value !== 'string' || value.length > URL_LIMIT || !/^https?:\/\//i.test(value)) {
    return false
  }
  try {
    return !/\s/.test(value) && Boolean(new URL(value).hostname)
  } catch {
    return false
  }
}

function isImportItem(item: unknown): item is ImportItem {
  return typeof item === 'object' && item !== null &&
    Object.keys(item).length === 4 &&
    'text' in item && typeof item.text === 'string' && item.text.length <= BLOCK_LIMIT &&
    'kind' in item && (item.kind === 'pre' || item.kind === 'code' || item.kind === 'editor') &&
    'inline' in item && typeof item.inline === 'boolean' &&
    'partial' in item && typeof item.partial === 'boolean'
}

export function parseImport(hash: string): ImportResult {
  const fragment = hash.replace(/^#/, '')
  if (!fragment) return { error: 'empty' }
  if (fragment.length > TRANSFER_LIMIT) return { error: 'oversized' }
  try {
    const value: unknown = JSON.parse(decodeURIComponent(fragment))
    if (!value || typeof value !== 'object' ||
      !('title' in value) || typeof value.title !== 'string' || value.title.length > TITLE_LIMIT ||
      !('url' in value) || !isSourceUrl(value.url)
    ) return { error: 'invalid' }
    const { title, url } = value
    if ('v' in value) {
      if (value.v !== 2 || Object.keys(value).length !== 4 ||
        !('items' in value) || !Array.isArray(value.items) ||
        value.items.length > BLOCK_COUNT_LIMIT || !value.items.every(isImportItem)
      ) return { error: 'invalid' }
      if (!value.items.length) return { error: 'empty' }
      return { payload: { v: 2, title, url, items: value.items } }
    }
    if (Object.keys(value).length !== 3 ||
      !('blocks' in value) || !Array.isArray(value.blocks) ||
      value.blocks.length > BLOCK_COUNT_LIMIT ||
      value.blocks.some(block => typeof block !== 'string' || block.length > BLOCK_LIMIT || !block.trim())
    ) return { error: 'invalid' }
    if (!value.blocks.length) return { error: 'empty' }
    return { payload: { title, url, blocks: value.blocks } }
  } catch {
    return { error: 'invalid' }
  }
}

export function readImportFragment(
  location: Pick<Location, 'hash' | 'pathname' | 'search'>,
  history: Pick<History, 'state' | 'replaceState'>,
): ImportResult {
  const { hash, pathname, search } = location
  if (hash) history.replaceState(history.state, '', pathname + search)
  return parseImport(hash)
}

function fencedBlock(code: string): string {
  let backticks = 3
  let tildes = 3
  for (const [run] of code.matchAll(/`+|~+/g)) {
    if (run[0] === '`') backticks = Math.max(backticks, run.length + 1)
    else tildes = Math.max(tildes, run.length + 1)
  }
  const fence = backticks <= tildes ? '`'.repeat(backticks) : '~'.repeat(tildes)
  return `${fence}\n${code}\n${fence}`
}

export function importSubmission(
  payload: LegacyImportPayload, selected: number[],
): components['schemas']['CodeSubmission'] {
  return {
    title: payload.title,
    source_url: payload.url,
    code: selected.map(index => fencedBlock(payload.blocks[index])).join('\n\n'),
  }
}

// This function is serialized as a bookmarklet, so its dependencies must be local or passed in.
function collect(
  destination: string, transferLimit: number, titleLimit: number,
  urlLimit: number, blockLimit: number, countLimit: number,
) {
  const items: ImportItem[] = []
  const editors = [
    ['.cm-content', '.cm-line', false],
    ['.CodeMirror-code', '.CodeMirror-line', false],
    ['.view-lines', '.view-line', true],
    ['.ace_text-layer', '.ace_line', true],
  ] as const

  function walk(root: Document | ShadowRoot | Element, insidePre = false) {
    for (const element of root.children) {
      const editor = editors.find(([container]) => element.matches(container))
      if (editor) {
        const lines = element.querySelectorAll(editor[1])
        if (lines.length) {
          const text = Array.from(lines, line => line.textContent ?? '').join('\n')
          items.push({ text, kind: 'editor', inline: false, partial: editor[2] })
          continue
        }
      }
      const isPre = element.localName === 'pre'
      if (isPre || (element.localName === 'code' && !insidePre && !element.querySelector('pre'))) {
        const text = element.textContent ?? ''
        items.push({
          text, kind: isPre ? 'pre' : 'code', inline: !isPre && !/[\r\n]/.test(text), partial: false,
        })
      }
      if (element.shadowRoot) walk(element.shadowRoot, insidePre || isPre)
      walk(element, insidePre || isPre)
    }
  }

  walk(document)
  const url = location.href
  const warn = () => window.alert(
    'This page exceeds the transfer limit. Copy fewer blocks and paste them into WorksFr.',
  )
  if (url.length > urlLimit || items.length > countLimit ||
    items.some(item => item.text.length > blockLimit)) {
    warn()
    return
  }
  const title = document.title.slice(0, titleLimit)
  const payload = encodeURIComponent(JSON.stringify({ v: 2, title, url, items }))
  if (payload.length > transferLimit) {
    warn()
    return
  }
  window.open(destination + payload, '_blank', 'noopener,noreferrer')
}

export function createBookmarklet(origin: string): string {
  const destination = new URL('/send', origin).href + '#'
  const args = [destination, TRANSFER_LIMIT, TITLE_LIMIT, URL_LIMIT, BLOCK_LIMIT, BLOCK_COUNT_LIMIT]
  const source = `(${collect.toString()})(${args.map(arg => JSON.stringify(arg)).join(',')});`
  // Preserve source newlines and keep the destination's hash inside the URL's script.
  return `javascript:${source.replace(/[%\r\n\t#?]/g, encodeURIComponent)}`
}
