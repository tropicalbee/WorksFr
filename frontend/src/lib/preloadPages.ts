type PageLoader = (() => Promise<unknown>) | null

export function sharePageImport<T>(load: () => Promise<T>): () => Promise<T> {
  let pending: Promise<T> | undefined
  return () => pending ??= load().catch(error => {
    pending = undefined
    throw error
  })
}

export function createPagePreloader(loaders: readonly PageLoader[]) {
  let started = false

  function preload() {
    if (started) return
    started = true
    for (const load of loaders) {
      // A speculative import failure should not prevent navigation.
      if (load) void load().catch(() => {})
    }
  }

  return function schedulePreload() {
    if (started) return () => {}
    if (typeof window.requestIdleCallback === 'function') {
      const id = window.requestIdleCallback(preload)
      return () => window.cancelIdleCallback(id)
    }
    const timer = window.setTimeout(preload, 0)
    return () => window.clearTimeout(timer)
  }
}
