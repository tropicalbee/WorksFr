// @vitest-environment jsdom

import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { readPositions, restoreScroll, savePosition } from './scrollRestore'

let y = 0
let height = 1000
const scrollTo = vi.fn((_x: number, top: number) => { y = top })

beforeEach(() => {
  y = 0
  height = 1000
  scrollTo.mockClear()
  sessionStorage.clear()
  vi.useFakeTimers()
  vi.stubGlobal('scrollTo', scrollTo)
  vi.spyOn(window, 'scrollY', 'get').mockImplementation(() => y)
  vi.spyOn(document.documentElement, 'scrollHeight', 'get').mockImplementation(() => height)
  vi.spyOn(window, 'innerHeight', 'get').mockReturnValue(800)
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('keeps one rounded position per history entry', () => {
  savePosition('a', 120.6)
  savePosition('b', 40)
  savePosition('a', 300)
  expect(readPositions()).toEqual({ a: 300, b: 40 })
})

it('reads nothing from a damaged store', () => {
  sessionStorage.setItem('worksfr:scroll', '{nope')
  expect(readPositions()).toEqual({})
})

it('waits until the page is tall enough, then scrolls there and stops', () => {
  const stop = restoreScroll(2000)
  vi.advanceTimersByTime(100)
  expect(scrollTo).not.toHaveBeenCalled()
  height = 4000
  vi.advanceTimersByTime(100)
  expect(scrollTo).toHaveBeenCalledWith(0, 2000)
  const calls = scrollTo.mock.calls.length
  vi.advanceTimersByTime(1000)
  expect(scrollTo).toHaveBeenCalledTimes(calls)
  stop()
})

it('scrolls again when the layout moves the page afterwards', () => {
  height = 4000
  restoreScroll(2000)
  vi.advanceTimersByTime(50)
  y = 1900
  vi.advanceTimersByTime(50)
  expect(scrollTo).toHaveBeenLastCalledWith(0, 2000)
})

it('gives up when the page never gets tall enough', () => {
  restoreScroll(2000, 500)
  vi.advanceTimersByTime(2000)
  expect(scrollTo).not.toHaveBeenCalled()
  height = 4000
  vi.advanceTimersByTime(500)
  expect(scrollTo).not.toHaveBeenCalled()
})

it('stops when the visitor scrolls on their own', () => {
  restoreScroll(2000)
  window.dispatchEvent(new Event('wheel'))
  height = 4000
  vi.advanceTimersByTime(500)
  expect(scrollTo).not.toHaveBeenCalled()
})
