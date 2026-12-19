import type { MouseEvent } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router'

// Goes back when the previous history entry belongs to this site (the router gives the first entry the key
// "default"), and falls back to the home page for a report opened from outside.
export function BackLink() {
  const navigate = useNavigate()
  const insideSite = useLocation().key !== 'default'

  function goBack(event: MouseEvent) {
    if (!insideSite) return
    event.preventDefault()
    navigate(-1)
  }

  return (
    <div className="report-back-row">
      <Link to="/" className="report-back" onClick={goBack}><ArrowLeft aria-hidden="true" />Back</Link>
    </div>
  )
}
