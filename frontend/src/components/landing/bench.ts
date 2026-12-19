import { useEffect, useState } from 'react'

export type Bench = {
  run_date: string
  providers: string[]
  tutorials: number
  broken: number
  plain_fixed: number
  worksfr_fixed: number
}

export const BENCH_SUMMARY_URL = 'https://github.com/tropicalbee/WorksFr/blob/main/bench/baseline/SUMMARY.md'

let pending: Promise<Bench> | null = null

export function loadBench(): Promise<Bench> {
  pending ??= fetch('/showcase/bench.json')
    .then(response => {
      if (!response.ok) throw new Error(String(response.status))
      return response.json() as Promise<Bench>
    })
    .catch((error: unknown) => { pending = null; throw error })
  return pending
}

export function clearBenchCache() {
  pending = null
}

export function useBench(): Bench | null {
  const [bench, setBench] = useState<Bench | null>(null)
  useEffect(() => {
    let live = true
    loadBench().then(data => { if (live) setBench(data) }).catch(() => {})
    return () => { live = false }
  }, [])
  return bench
}

// Width of a bar's fill: the exact share, one decimal.
export const share = (count: number, total: number): string => `${total ? (100 * count / total).toFixed(1) : '0'}%`

export const percent = (count: number, total: number): number => (total ? Math.round(100 * count / total) : 0)

export function benchDate(bench: Bench): string {
  return new Intl.DateTimeFormat('en', { year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC' })
    .format(new Date(`${bench.run_date}T00:00:00Z`))
}
