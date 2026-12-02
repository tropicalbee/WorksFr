import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { createCheck } from '@/api/checkSource'
import type { components } from '@/api/schema'
import { SiteHeader } from '@/components/SiteHeader'
import { LandingFooter } from '@/components/landing/LandingFooter'
import { Button } from '@/components/ui/button'
import { importSubmission, readImportFragment } from '@/lib/bookmarklet'
import type { CollectedImportPayload, ImportResult, LegacyImportPayload } from '@/lib/bookmarklet'
import { backendUnreachable, checkStartFailed, responseDetail } from '@/live/useLiveCheck'
import '@/components/landing/landing.css'
import '@/components/legal.css'

type PreviewBlock = components['schemas']['PreviewBlock']
type ReadyImport = { payload: LegacyImportPayload; preview?: PreviewBlock[]; notice?: string }
type SendState = ReadyImport | Extract<ImportResult, { error: string }> | { cleaning: true }

async function cleanImport(payload: CollectedImportPayload): Promise<ReadyImport> {
  const { title, url, items } = payload
  const body: components['schemas']['ImportPreviewRequest'] = { title, url, items }
  try {
    const response = await fetch('/api/imports/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!response.ok) throw new Error(String(response.status))
    const { blocks } = await response.json() as components['schemas']['ImportPreview']
    return { payload: { title, url, blocks: blocks.map(block => block.text) }, preview: blocks }
  } catch {
    return {
      payload: { title, url, blocks: items.map(item => item.text) },
      notice: 'Could not clean these blocks, so all are ticked. Untick any items you want to skip.',
    }
  }
}

export function SendPreview({
  payload, preview, notice, onCheck, busy = false, error,
}: ReadyImport & {
  onCheck: (selected: number[]) => void
  busy?: boolean
  error?: string
}) {
  const [included, setIncluded] = useState(
    () => payload.blocks.map((_, index) => preview?.[index].selected ?? true),
  )
  const selected = included.flatMap((checked, index) => checked ? [index] : [])
  const main: number[] = []
  const skipped: number[] = []
  payload.blocks.forEach((_, index) => {
    const group = preview?.[index].selected === false ? skipped : main
    group.push(index)
  })

  function renderBlocks(indices: number[], label: string) {
    return (
      <div className="overflow-x-auto rounded-lg border border-border bg-card">
        <table className="w-full table-fixed text-left text-sm" aria-label={label}>
          <thead className="bg-secondary">
            <tr>
              <th scope="col" className="w-16 px-3 py-2">Use</th>
              <th scope="col" className="px-3 py-2">Code preview</th>
              <th scope="col" className="w-16 px-3 py-2">Lines</th>
            </tr>
          </thead>
          <tbody>
            {indices.map(index => {
              const code = payload.blocks[index]
              const note = preview?.[index].note
              return (
                <tr className="border-t border-border align-top" key={index}>
                  <td className="px-3 py-2">
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        aria-label={`Include block ${index + 1}`}
                        checked={included[index]}
                        disabled={busy}
                        onChange={event => {
                          const checked = event.currentTarget.checked
                          setIncluded(previous => previous.map((value, i) => i === index ? checked : value))
                        }}
                      />
                      {index + 1}
                    </label>
                  </td>
                  <td className="px-3 py-2">
                    <pre className="max-h-48 overflow-auto rounded-md bg-secondary p-2" tabIndex={0} role="region" aria-label={`Code block ${index + 1}`}>{code}</pre>
                    {note && <p className="metadata">{note}</p>}
                  </td>
                  <td className="px-3 py-2">{code.split(/\r\n|\r|\n/).length}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    )
  }

  return (
    <>
      <p className="metadata">Import preview</p>
      <h1 className="wrap-anywhere">{payload.title || 'Imported tutorial'}</h1>
      <p className="metadata wrap-anywhere">{payload.url}</p>
      {notice && <p className="metadata" role="status">{notice}</p>}
      <form onSubmit={event => {
        event.preventDefault()
        if (!busy && selected.length) onCheck(selected)
      }}>
        {main.length > 0 && renderBlocks(main, 'Imported code blocks')}
        {skipped.length > 0 && (
          <details className="group mt-2 rounded-lg border border-border bg-card">
            <summary className="cursor-pointer px-3 py-2 text-sm">
              {skipped.length} skipped {skipped.length === 1 ? 'block' : 'blocks'}
              <span className="float-right font-medium group-open:hidden">Show</span>
              <span className="float-right hidden font-medium group-open:inline">Hide</span>
            </summary>
            <div className="px-3 pb-3">{renderBlocks(skipped, 'Skipped code blocks')}</div>
          </details>
        )}
        <div className="mt-4 flex flex-wrap items-baseline justify-between gap-2">
          <p className="metadata">{busy ? 'Starting check…' : 'Nothing has run yet.'}</p>
          <Button type="submit" disabled={!selected.length || busy}>Check selected code</Button>
        </div>
        {error && <p className="lp-error" role="alert">{error}</p>}
      </form>
    </>
  )
}

export default function SendPage() {
  const navigate = useNavigate()
  const [result, setResult] = useState<SendState | null>(null)
  const fragmentRead = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    if (fragmentRead.current) return
    fragmentRead.current = true
    const imported = readImportFragment(window.location, window.history)
    queueMicrotask(() => {
      if ('error' in imported) {
        setResult(imported)
      } else if ('v' in imported.payload) {
        setResult({ cleaning: true })
        void cleanImport(imported.payload).then(setResult)
      } else {
        setResult({ payload: imported.payload })
      }
    })
  }, [])

  async function check(payload: LegacyImportPayload, selected: number[]) {
    const body = importSubmission(payload, selected)
    if (body.code.length > 200_000) {
      setError('The selected blocks exceed the paste limit. Uncheck some blocks and try again.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const response = await createCheck('code', {
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      if (!response.ok) {
        setError(await responseDetail(response) ?? checkStartFailed)
        return
      }
      const created = await response.json() as components['schemas']['CheckCreated']
      navigate(`/checks/${encodeURIComponent(created.check_id)}`, { replace: true })
    } catch {
      setError(backendUnreachable)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <SiteHeader />
      <div className="lp-page">
        <main className="legal !max-w-4xl">
          {!result ? <p>Reading imported code…</p> : 'cleaning' in result ? (
            <p role="status">Cleaning the blocks...</p>
          ) : 'payload' in result ? result.payload.blocks.length ? (
            <SendPreview
              {...result}
              onCheck={selected => void check(result.payload, selected)}
              busy={busy}
              error={error}
            />
          ) : <><h1>No code received</h1><p><Link to="/try#bookmarklet" className="underline underline-offset-2">Set up the bookmarklet</Link></p></> : (
            <>
              <h1>{result.error === 'oversized' ? 'Transfer too large' : 'No code received'}</h1>
              <p className="metadata">
                {result.error === 'oversized'
                  ? 'This page exceeds the 200 KB limit. Copy fewer blocks and paste them into WorksFr.'
                  : result.error === 'invalid'
                    ? 'The transfer could not be read. Open the tutorial and run the bookmarklet again.'
                    : 'Open a tutorial and run the bookmarklet again.'}
              </p>
              {result.error !== 'oversized' && <p><Link to="/try#bookmarklet" className="underline underline-offset-2">Set up the bookmarklet</Link></p>}
            </>
          )}
        </main>
        <LandingFooter />
      </div>
    </>
  )
}
