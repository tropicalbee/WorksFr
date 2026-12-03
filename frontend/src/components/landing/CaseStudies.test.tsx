import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { expect, it } from 'vitest'
import data from '../../../public/showcase/case-studies.json'
import { CaseStudies } from './CaseStudies.tsx'
import { CaseStudyStats } from './CaseStudyStats'

it.each([1, 2])('labels %i partial fixes with the sandbox limitation or saved reason', count => {
  for (const reason of [null, 'missing API key']) {
    const markup = renderToStaticMarkup(<MemoryRouter><CaseStudies data={{
      ...data, tutorials: [{ ...data.tutorials[0], fixed_unverified: count, unverified_reason: reason }],
    }} /></MemoryRouter>)
    expect(markup).toContain(`+${count} partial ${count === 1 ? 'fix' : 'fixes'}`)
    expect(markup).toContain(reason
      ? 'Ran past the broken line, then stopped: missing API key.'
      : 'Ran past the broken line, then stopped at the API call: the sandbox has no key or network.')
  }
})

it('uses saved data counts in the lede and unchecked-step explanation', () => {
  const markup = renderToStaticMarkup(<MemoryRouter><CaseStudies data={{
    ...data, tutorial_totals: { ...data.tutorial_totals, count: 27, cant_verify_steps: 83 },
  }} /></MemoryRouter>)
  expect(markup).toContain("An AI answers from memory. We ran 27 real tutorials step by step on today&#x27;s libraries and show what happened.")
  expect(markup).toContain("83 steps could not be checked, so they are marked Can&#x27;t verify with the reason, never guessed.")
})

it('labels the stats with the approved copy and computed counts', () => {
  const markup = renderToStaticMarkup(<CaseStudyStats data={data} />)
  expect(markup).toContain('aria-label="What actually ran"')
  expect(markup).toContain('tutorials broke on current libraries')
  expect(markup).toContain('fixes shown only after they ran clean')
  expect(markup).toContain('AI-written snippets were outdated')
  expect(markup).toContain(`${data.tutorial_totals.library_breaks} of ${data.tutorial_totals.count}`)
})

it('keeps site and language in row names and shows only positive mobile counts', () => {
  const tutorial = { ...data.tutorials[0], broken: 0, fixed: 2, fixed_unverified: 1, cant_verify: 7 }
  const markup = renderToStaticMarkup(<MemoryRouter><CaseStudies data={{ ...data, tutorials: [tutorial] }} /></MemoryRouter>)
  expect(markup).toContain(`aria-label="${tutorial.title}: ${tutorial.site}, ${tutorial.language}"`)
  const counts = markup.match(/<td class="hidden lp-case-mobile-counts"[\s\S]*?<\/td>/)?.[0]
  expect(counts).toContain('data-status="fixed"')
  expect(counts).toContain('data-status="partial"')
  expect(counts).toContain('<b>2</b> fixed')
  expect(counts).toContain('<b>1</b> partial')
  expect(counts).toContain('aria-label="1 partial fix"')
  expect(counts).not.toContain('data-status="broken"')
  expect(counts).not.toContain('verify')
})
