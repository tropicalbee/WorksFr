import { useEffect, useRef, useState } from 'react'

export function useCopyStatus(failureMessage: string, resetAfter?: number) {
  const [status, setStatus] = useState('')
  const timer = useRef<number | undefined>(undefined)
  const request = useRef(0)

  useEffect(() => () => {
    request.current += 1
    window.clearTimeout(timer.current)
  }, [])

  async function copy(text: string) {
    const id = ++request.current
    window.clearTimeout(timer.current)
    setStatus('')
    let message = 'Copied'
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      message = failureMessage
    }
    if (request.current !== id) return
    setStatus(message)
    if (resetAfter !== undefined) {
      timer.current = window.setTimeout(() => setStatus(''), resetAfter)
    }
  }

  return { copy, status }
}
