import { useEffect, useRef, useState } from 'react'
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'

const groups = [
  { id: 'run', title: 'Run WorksFr yourself', entries: [
    { id: 'steps', title: 'Steps' }, { id: 'why', title: 'Why no live demo' },
  ] },
  { id: 'bm', title: 'Use a bookmarklet', entries: [
    { id: 'setup', title: 'Set it up' }, { id: 'using', title: 'Using it' },
  ] },
]
const scrollKeys = new Set(['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '])

export function TrySidebar({ showcase, open, onToggle }: { showcase: boolean; open: boolean; onToggle: () => void }) {
  const [active, setActive] = useState('steps')
  const locked = useRef<string | null>(null)

  useEffect(() => {
    const entries = (showcase ? groups.slice(0, 1) : groups).flatMap(group => group.entries)
    let frame: number | null = null

    function spy() {
      if (locked.current) return
      let best = entries[0].id
      let bestTop = -Infinity
      for (const entry of entries) {
        const top = document.getElementById(entry.id)?.getBoundingClientRect().top
        if (top !== undefined && top <= 140 && top >= bestTop) {
          best = entry.id
          bestTop = top
        }
      }
      const height = document.documentElement.scrollHeight
      if (window.scrollY > 0 && window.innerHeight + window.scrollY >= height - 2) {
        best = entries[entries.length - 1].id
      }
      setActive(best)
    }

    function onScroll() {
      if (frame !== null) return
      frame = -1
      const id = window.requestAnimationFrame(() => {
        frame = null
        spy()
      })
      if (frame !== null) frame = id
    }

    function unlock(event: Event) {
      if (!locked.current) return
      if (event instanceof KeyboardEvent && (!scrollKeys.has(event.key) || event.defaultPrevented)) return
      locked.current = null
      spy()
    }

    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll, { passive: true })
    const inputs = ['wheel', 'touchstart', 'keydown']
    inputs.forEach(event => window.addEventListener(event, unlock, { passive: true }))
    spy()
    return () => {
      if (frame !== null) window.cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
      inputs.forEach(event => window.removeEventListener(event, unlock))
    }
  }, [showcase])

  const label = open ? 'Hide page navigation' : 'Show page navigation'
  const Icon = open ? PanelLeftClose : PanelLeftOpen
  return (
    <div className="try-rail">
      <button type="button" className="try-collapse" aria-expanded={open} aria-controls="try-nav"
        aria-label={label} title={label} onClick={onToggle}>
        <Icon aria-hidden="true" />
      </button>
      <nav className="try-side" id="try-nav" aria-label="On this page" hidden={!open}>
      {groups.map(group => {
        const entries = showcase && group.id === 'bm' ? [] : group.entries
        return (
          <div key={group.id} className="try-grp" role="group" aria-label={group.title}>
            <a
              className={entries.some(entry => entry.id === active) ? 'try-gt try-cur' : 'try-gt'}
              href={`#${group.id}`}
              onClick={() => { locked.current = null }}
            >{group.title}</a>
            {entries.length > 0 && <ul>
              {entries.map(entry => (
                <li key={entry.id}>
                  <a
                    href={`#${entry.id}`}
                    aria-current={entry.id === active ? 'location' : undefined}
                    onClick={() => {
                      locked.current = entry.id
                      setActive(entry.id)
                    }}
                  >{entry.title}</a>
                </li>
              ))}
            </ul>}
          </div>
        )
      })}
      </nav>
    </div>
  )
}
