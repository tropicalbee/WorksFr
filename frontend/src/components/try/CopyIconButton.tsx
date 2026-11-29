import { useEffect, useRef, useState } from 'react'
import { Check, Copy } from 'lucide-react'

/** Icon-only copy button. Shows a check for 1.5s after a successful copy. */
export function CopyIconButton({ text, onCopy }: { text: string; onCopy: (text: string) => Promise<boolean> }) {
  const [copied, setCopied] = useState(false)
  const timer = useRef<number | undefined>(undefined)
  const request = useRef(0)

  useEffect(() => () => {
    request.current += 1
    window.clearTimeout(timer.current)
  }, [])

  async function click() {
    const id = ++request.current
    window.clearTimeout(timer.current)
    setCopied(false)
    const ok = await onCopy(text)
    if (request.current !== id || !ok) return
    setCopied(true)
    timer.current = window.setTimeout(() => setCopied(false), 1500)
  }

  const Icon = copied ? Check : Copy
  return (
    <button type="button" className="copy-command" aria-label="Copy command" title="Copy command"
      data-copied={copied ? '' : undefined} onClick={() => void click()}>
      <Icon className="i" aria-hidden="true" />
    </button>
  )
}
