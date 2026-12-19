// @vitest-environment jsdom

import { act, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, useNavigate } from 'react-router'
import type { NavigateFunction } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ScrollToTop } from './ScrollToTop'

let y = 0
const scrollTo = vi.fn((_x: number, top: number) => { y = top })
const router: { navigate?: NavigateFunction } = {}
const navigate = ((to: never) => router.navigate!(to)) as NavigateFunction
let root: ReturnType<typeof createRoot> | undefined

function Probe() {
  const go = useNavigate()
  useEffect(() => { router.navigate = go })
  return null
}

async function mount(entry: string) {
  const host = document.createElement('div')
  const current = createRoot(host)
  root = current
  await act(async () => current.render(<MemoryRouter initialEntries={[entry]}><ScrollToTop /><Probe /></MemoryRouter>))
}

// The visitor scrolls: the page reports it and the next frame stores it.
async function scrollTo_(top: number) {
  y = top
  window.dispatchEvent(new Event('scroll'))
  await act(async () => { vi.advanceTimersByTime(50) })
}

beforeEach(() => {
  y = 0
  scrollTo.mockClear()
  sessionStorage.clear()
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.useFakeTimers()
  vi.stubGlobal('scrollTo', scrollTo)
  vi.spyOn(window, 'scrollY', 'get').mockImplementation(() => y)
  vi.spyOn(document.documentElement, 'scrollHeight', 'get').mockReturnValue(10000)
  vi.spyOn(window, 'innerHeight', 'get').mockReturnValue(800)
})

afterEach(() => {
  act(() => root?.unmount())
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('goes to the top on a new page, and back to where you were on back', async () => {
  await mount('/')
  await scrollTo_(3200)
  await act(async () => { await navigate('/checks/one') })
  expect(scrollTo).toHaveBeenLastCalledWith(0, 0)
  await act(async () => { await navigate(-1) })
  await act(async () => { vi.advanceTimersByTime(100) })
  expect(scrollTo).toHaveBeenLastCalledWith(0, 3200)
  expect(y).toBe(3200)
})

it('goes forward to the position left on the later page', async () => {
  await mount('/')
  await act(async () => { await navigate('/checks/one') })
  await scrollTo_(900)
  await act(async () => { await navigate(-1) })
  await act(async () => { vi.advanceTimersByTime(100) })
  await act(async () => { await navigate(1) })
  await act(async () => { vi.advanceTimersByTime(100) })
  expect(y).toBe(900)
})

it('leaves a hash to the page that owns the target', async () => {
  await mount('/')
  await act(async () => { await navigate('/proof#recent') })
  expect(scrollTo).not.toHaveBeenCalled()
})

it('keeps the position when only the hash changes', async () => {
  await mount('/')
  await scrollTo_(500)
  await act(async () => { await navigate('/#how') })
  expect(scrollTo).not.toHaveBeenCalled()
})
