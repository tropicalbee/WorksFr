import { formatCaseStudyStats } from './caseStudies'
import type { CaseStudyData } from './caseStudies'

export function CaseStudyStats({ data }: { data: CaseStudyData }) {
  const { tutorialsBroken, stepsFixed, snippetsUsingRemovedApis } = formatCaseStudyStats(
    data.tutorial_totals, data.agent_test,
  )

  return (
    <div className="lp-case-stats">
      <p className="lp-muted">What actually ran</p>
      <ul aria-label="What actually ran">
        <li>
          <strong>{tutorialsBroken}</strong>
          <span>tutorials broke on current libraries</span>
        </li>
        <li>
          <strong>{stepsFixed}</strong>
          <span>fixes shown only after they ran clean</span>
        </li>
        <li>
          <strong>{snippetsUsingRemovedApis}</strong>
          <span>AI-written snippets were outdated</span>
        </li>
      </ul>
      {data.selection && <p className="lp-case-selection">{data.selection}</p>}
    </div>
  )
}
