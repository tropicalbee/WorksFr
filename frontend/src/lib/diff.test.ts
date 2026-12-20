import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
import type { CheckReport } from '@/api/types'
import { diffLines, withoutEarlierCode } from './diff'

const changedLines = (report: string, stepNumber: number) => {
  const steps = (JSON.parse(readFileSync(`public/showcase/checks/${report}.json`, 'utf8')) as CheckReport).steps ?? []
  const step = steps[stepNumber - 1]
  const earlier = steps.slice(0, stepNumber - 1).flatMap(item => [item.original_code, item.final_code])
  return diffLines(step.original_code, withoutEarlierCode(step.original_code, step.final_code, earlier))
    .flat()
    .filter(line => line.kind === 'added')
    .map(line => line.text.trim())
}

it.each([
  ['1ddcc5011858457eb44144cf45535205', 7, ['Series.iloc[0]']],
  ['83b633af0f77436aab1adc6477a9cde7', 2, [
    's = pd.DataFrame([[1.3, 9]], columns=["A", "B"])',
    'print(s)',
    't = pd.concat([t, s], ignore_index=True)',
    'print(t)',
    'print(t.dtypes)',
  ]],
])('shows only the lines report %s step %i changed', (report, stepNumber, expected) => {
  expect(changedLines(report, stepNumber)).toEqual(expected)
})

it('keeps a replacement whose first line is the step\'s own first line', () => {
  const original = 'import pandas as pd\nr = a.append(b)'
  const replacement = 'import pandas as pd\nr = pd.concat([a, b])'
  expect(withoutEarlierCode(original, replacement, ['import pandas as pd'])).toBe(replacement)
})

it('keeps a new line at the top of a replacement', () => {
  const replacement = 'import numpy as np\nx = np.sqrt(4)'
  expect(withoutEarlierCode('x = sqrt(4)', replacement, ['import pandas as pd'])).toBe(replacement)
})
