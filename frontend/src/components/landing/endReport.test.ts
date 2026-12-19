import { expect, it } from 'vitest'
import { endTitle } from './endReport'

it('drops a trailing one-word site name', () => {
  expect(endTitle('Append data to an empty Pandas DataFrame - GeeksforGeeks')).toBe('Append data to an empty Pandas DataFrame')
})

it('keeps titles without a site suffix', () => {
  expect(endTitle('Append data to a DataFrame')).toBe('Append data to a DataFrame')
  expect(endTitle('Scikit-Learn Tutorial: Python Machine Learning Model Building | Codecademy')).toBe(
    'Scikit-Learn Tutorial: Python Machine Learning Model Building | Codecademy',
  )
  expect(endTitle('Python - Part 2 of 3')).toBe('Python - Part 2 of 3')
  expect(endTitle('Pandas - Data - Frames')).toBe('Pandas - Data')
  expect(endTitle('- Solo')).toBe('- Solo')
})
