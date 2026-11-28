// @vitest-environment jsdom

import { afterEach, expect, it, vi } from 'vitest'
import { createPagePreloader, sharePageImport } from './preloadPages'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it('uses the timeout fallback, cancels on cleanup, and calls each import only once', () => {
  vi.useFakeTimers()
  vi.stubGlobal('requestIdleCallback', undefined)
  const one = vi.fn().mockResolvedValue(undefined)
  const two = vi.fn().mockRejectedValue(new Error('prefetch failed'))
  const schedule = createPagePreloader([one, two])
  schedule()()
  vi.runAllTimers()
  expect(one).not.toHaveBeenCalled()
  schedule()
  expect(one).not.toHaveBeenCalled()
  vi.runAllTimers()
  schedule()
  vi.runAllTimers()
  expect(one).toHaveBeenCalledOnce()
  expect(two).toHaveBeenCalledOnce()
})

it('uses the native idle callback when available', () => {
  const request = vi.fn<(callback: IdleRequestCallback) => number>().mockReturnValue(123)
  const cancel = vi.fn()
  vi.stubGlobal('requestIdleCallback', request)
  vi.stubGlobal('cancelIdleCallback', cancel)
  const load = vi.fn().mockResolvedValue(undefined)
  const stop = createPagePreloader([load])()
  expect(load).not.toHaveBeenCalled()
  request.mock.calls[0][0]({ didTimeout: false, timeRemaining: () => 10 })
  expect(load).toHaveBeenCalledOnce()
  stop()
  expect(cancel).toHaveBeenCalledWith(123)
})

it('shares the first route import and retries a failed speculative import on navigation', async () => {
  const firstImport = vi.fn().mockResolvedValue('first route')
  const otherImport = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce('other route')
  const firstRoute = sharePageImport(firstImport)
  const otherRoute = sharePageImport(otherImport)
  vi.stubGlobal('requestIdleCallback', undefined)
  vi.useFakeTimers()

  await firstRoute()
  createPagePreloader([firstRoute, otherRoute])()
  await vi.runAllTimersAsync()

  expect(firstImport).toHaveBeenCalledOnce()
  await expect(otherRoute()).resolves.toBe('other route')
  expect(otherImport).toHaveBeenCalledTimes(2)
})
