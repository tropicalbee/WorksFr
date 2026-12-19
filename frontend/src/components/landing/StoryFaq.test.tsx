// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import bench from '../../../public/showcase/bench.json'
import caseStudies from '../../../public/showcase/case-studies.json'
import { clearBenchCache } from './bench'
import { StoryFaq } from './StoryFaq'

let root: ReturnType<typeof createRoot> | undefined

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('fetch', vi.fn((url: string) =>
    Promise.resolve(new Response(JSON.stringify(url.includes('case-studies') ? caseStudies : bench)))))
  clearBenchCache()
})

afterEach(() => {
  act(() => root?.unmount())
  vi.unstubAllGlobals()
})

async function mount() {
  const host = document.createElement('div')
  document.body.append(host)
  const current = createRoot(host)
  root = current
  await act(async () => current.render(<MemoryRouter><StoryFaq /></MemoryRouter>))
  return host
}

it('renders eight questions with the first one open', async () => {
  const host = await mount()
  const triggers = Array.from(host.querySelectorAll('[data-slot="accordion-trigger"]'))
  expect(triggers.map(item => item.textContent)).toEqual([
    "Is it safe to run a tutorial's code?",
    'Why not just ask the chatbot I already use?',
    'Can my AI coding agent use it?',
    'Can it check a coding video on YouTube?',
    'What can I check?',
    'What does "Can\'t verify" mean?',
    'Does it grade the tutorial?',
    'Where does it run?',
  ])
  expect(triggers.map(item => item.getAttribute('data-state'))).toEqual(['open', 'closed', 'closed', 'closed', 'closed', 'closed', 'closed', 'closed'])
  expect(host.querySelector('[data-slot="accordion-content"]')?.textContent).toContain('no network while steps run')
})

it('opens another question, closes the first, and quotes bench.json', async () => {
  const host = await mount()
  const triggers = host.querySelectorAll<HTMLElement>('[data-slot="accordion-trigger"]')
  await act(async () => triggers[1].click())
  expect(triggers[0].getAttribute('data-state')).toBe('closed')
  expect(triggers[1].getAttribute('data-state')).toBe('open')
  const answer = host.querySelector('[data-slot="accordion-content"][data-state="open"]')?.textContent
  expect(answer).toContain(`On ${bench.broken} broken steps`)
  expect(answer).toContain('fixed 68%')
  expect(answer).toContain('fixed 81% in up to three tries')
})

it('links the YouTube answer to the saved check from the case studies', async () => {
  const host = await mount()
  const triggers = host.querySelectorAll<HTMLElement>('[data-slot="accordion-trigger"]')
  await act(async () => triggers[3].click())
  const link = host.querySelector('[data-slot="accordion-content"][data-state="open"] a') as HTMLAnchorElement
  const youtube = caseStudies.featured_examples.find(item => item.kind === 'YouTube')!
  expect(link.textContent).toBe('See a real check of a pandas video.')
  expect(link.getAttribute('href')).toBe(`/checks/${youtube.check_id}`)
  expect(youtube.check_id).toBe('154f8713010747368a674e004bb69d88')
})
