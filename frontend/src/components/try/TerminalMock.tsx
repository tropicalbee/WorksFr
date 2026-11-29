import { Check } from 'lucide-react'
import type { ReactNode } from 'react'
import { CopyIconButton } from './CopyIconButton'

/** The browser-mock frame used by every visual: three dots, then a monospace title. */
export function MockFrame({ title, titleClassName = '', lock = false, children }: {
  title: string
  titleClassName?: string
  lock?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="bar-mock">
      <div className="url">
        <span className="browser-controls" aria-hidden="true"><span /><span /><span /></span>
        {lock}
        <span className={`url-path ${titleClassName}`.trim()}>{title}</span>
      </div>
      {children}
    </div>
  )
}

export function TerminalMock({ step, unix, commands, onCopy, output }: {
  step: number
  unix: boolean
  commands: string[]
  onCopy: (text: string) => Promise<boolean>
  output?: ReactNode
}) {
  const prompt = unix ? '$' : 'PS>'
  return (
    <MockFrame title={unix ? 'Terminal' : 'Windows PowerShell'} titleClassName="terminal-title">
      <div className="terminal-lines" role="group" aria-label={`Terminal commands for step ${step}`}>
        {commands.map(command => (
          <div className="cmd" key={command}>
            <span className="terminal-prompt" aria-hidden="true">{prompt}</span>
            <code tabIndex={0}>{command}</code>
            <CopyIconButton text={command} onCopy={onCopy} />
          </div>
        ))}
        {output && <p className="terminal-output"><Check className="i" aria-hidden="true" /><span>{output}</span></p>}
      </div>
    </MockFrame>
  )
}
