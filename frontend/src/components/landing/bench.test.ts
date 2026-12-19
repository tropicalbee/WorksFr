// @vitest-environment node

import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
import type { Bench } from './bench'

const read = <T>(path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8')) as T

type Step = {
  check_id: string; idx: number; baseline_status: string; baseline_code: string; baseline_error: string
  worksfr_verdict: string; tutorial: string
}
type Results = { run_date: string; providers: string[]; tutorials: unknown[]; steps: Step[] }

const results = read<Results>('../../../../bench/baseline/results.json')
const bench = read<Bench>('../../../public/showcase/bench.json')

// The same steps bench/baseline/SUMMARY.md counts: skipped and sandbox_error steps are left out.
const counted = results.steps.filter(step => !['skipped', 'sandbox_error'].includes(step.baseline_status))


it('has the counts that SUMMARY.md reports', () => {
  expect(counted).toHaveLength(243)
  expect(counted.filter(step => step.baseline_status === 'clean')).toHaveLength(165)
  expect(counted.filter(step => step.worksfr_verdict === 'fixed')).toHaveLength(198)
  expect(results.tutorials).toHaveLength(59)
})

it('matches bench.json to results.json', () => {
  expect(bench.run_date).toBe(results.run_date)
  expect(bench.providers).toEqual(results.providers)
  expect(bench.tutorials).toBe(results.tutorials.length)
  expect(bench.broken).toBe(counted.length)
  expect(bench.plain_fixed).toBe(counted.filter(step => step.baseline_status === 'clean').length)
  expect(bench.worksfr_fixed).toBe(counted.filter(step => step.worksfr_verdict === 'fixed').length)
})
