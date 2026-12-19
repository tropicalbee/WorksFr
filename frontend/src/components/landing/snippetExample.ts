import { useEffect, useState } from 'react'
import { fetchCheckReport } from '@/api/checkSource'
import type { CheckReport } from '@/api/types'
import { formatCaseStudyStats, loadCaseStudies } from './caseStudies'
import type { CaseStudyData } from './caseStudies'
import { SNIPPET_CHECK_ID } from './sceneIds'

// The comparison example: one AI-written snippet that used a removed API, and the fix WorksFr ran for it.
export type SnippetExample = {
  before: string
  after: string
  error: string
  library: string
  argument: string
  test: string
}

const firstLine = (code: string) => code.split('\n').map(line => line.trim()).find(Boolean) ?? ''

export function buildSnippetExample(data: CaseStudyData, report: CheckReport): SnippetExample | null {
  const step = report.steps?.find(item => item.label === 'broken')
  if (!step) return null
  const before = firstLine(step.original_code)
  const target = before.split('=')[0].trim()
  const after = step.final_code.split('\n').map(line => line.trim()).find(line => line.startsWith(`${target} =`))
  if (!before || !after) return null
  const removed = step.explanation?.match(/^([\w-]+) [\d.]+ removed the (\w+) keyword argument/)
  const used = formatCaseStudyStats(data.tutorial_totals, data.agent_test).snippetsUsingRemovedApis
  return {
    before,
    after,
    error: step.reason ?? '',
    library: removed?.[1] ?? '',
    argument: removed?.[2] ?? '',
    test: `${used} snippets it wrote used removed APIs`,
  }
}

export type Run = { text: string; changed: boolean }

/**
 * Splits `line` into runs, marking the characters that are not in the longest common subsequence with `other`.
 * Marked runs lose their edge punctuation and spaces (an opening bracket stays), and runs without a letter or digit are not marked.
 */
export function diffRuns(line: string, other: string): Run[] {
  const n = line.length, m = other.length
  const table = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0))
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      table[i][j] = line[i] === other[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1])
    }
  }
  const changed = new Array<boolean>(n).fill(false)
  for (let i = 0, j = 0; i < n; ) {
    if (j < m && line[i] === other[j]) { i++; j++ }
    else if (j < m && table[i][j + 1] >= table[i + 1][j]) j++
    else changed[i++] = true
  }
  const runs: Run[] = []
  const push = (text: string, isChanged: boolean) => {
    if (!text) return
    const last = runs[runs.length - 1]
    if (last && last.changed === isChanged) last.text += text
    else runs.push({ text, changed: isChanged })
  }
  for (let i = 0; i < n; ) {
    let end = i
    while (end < n && changed[end] === changed[i]) end++
    const text = line.slice(i, end)
    if (changed[i] && /\w/.test(text)) {
      const lead = /^\W*/.exec(text)![0].length
      const tail = /[^\w([{]*$/.exec(text)![0].length
      push(text.slice(0, lead), false)
      push(text.slice(lead, text.length - tail), true)
      push(text.slice(text.length - tail), false)
    } else push(text, false)
    i = end
  }
  return runs
}

let pending: Promise<SnippetExample | null> | null = null

export function loadSnippetExample(): Promise<SnippetExample | null> {
  const signal = new AbortController().signal
  pending ??= Promise.all([
    loadCaseStudies(signal),
    fetchCheckReport(SNIPPET_CHECK_ID, signal).then(response => {
      if (!response.ok) throw new Error(String(response.status))
      return response.json() as Promise<CheckReport>
    }),
  ]).then(([data, report]) => buildSnippetExample(data, report))
    .catch((error: unknown) => { pending = null; throw error })
  return pending
}

export function clearSnippetCache() {
  pending = null
}

export function useSnippetExample(): SnippetExample | null {
  const [example, setExample] = useState<SnippetExample | null>(null)
  useEffect(() => {
    let live = true
    loadSnippetExample().then(data => { if (live) setExample(data) }).catch(() => {})
    return () => { live = false }
  }, [])
  return example
}
