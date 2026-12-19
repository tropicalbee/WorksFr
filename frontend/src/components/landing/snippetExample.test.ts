// @vitest-environment node

import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
import type { CheckReport } from '@/api/types'
import type { CaseStudyData } from './caseStudies'
import { SNIPPET_CHECK_ID } from './sceneIds'
import { buildSnippetExample, diffRuns } from './snippetExample'

const read = <T>(path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8')) as T
const data = read<CaseStudyData>('../../../public/showcase/case-studies.json')
const report = read<CheckReport>(`../../../public/showcase/checks/${SNIPPET_CHECK_ID}.json`)

it('builds the example from the case studies and the saved check', () => {
  const example = buildSnippetExample(data, report)!
  const step = report.steps!.find(item => item.label === 'broken')!
  expect(step.verdict).toBe('fixed')
  expect(example.before).toBe('rmse = mean_squared_error(y_true, y_pred, squared=False)')
  expect(example.before).toBe(step.original_code.split('\n')[0])
  expect(example.after).toBe('rmse = np.sqrt(mean_squared_error(y_true, y_pred))')
  expect(step.final_code).toContain(example.after)
  expect(example.error).toBe(step.reason)
  expect(example.error).toBe("TypeError: got an unexpected keyword argument 'squared'")
  expect(example.library).toBe('scikit-learn')
  expect(example.argument).toBe('squared')
  const { snippets, broke, hidden_removed_api: hidden } = data.agent_test
  expect(example.test).toBe(`${broke + hidden} of ${snippets} snippets it wrote used removed APIs`)
  expect(example.test).toBe('4 of 20 snippets it wrote used removed APIs')
})

it('underlines what differs between the two lines', () => {
  const example = buildSnippetExample(data, report)!
  const changed = (line: string, other: string) => diffRuns(line, other).filter(run => run.changed).map(run => run.text)
  expect(changed(example.before, example.after)).toEqual(['squared=False'])
  expect(changed(example.after, example.before)).toEqual(['np.sqrt('])
  expect(diffRuns(example.before, example.after).map(run => run.text).join('')).toBe(example.before)
})

it('marks nothing when the lines are the same', () => {
  expect(diffRuns('a = 1', 'a = 1')).toEqual([{ text: 'a = 1', changed: false }])
})
