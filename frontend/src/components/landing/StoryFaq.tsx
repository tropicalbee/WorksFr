import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion'
import { percent, useBench } from './bench'
import { loadCaseStudies } from './caseStudies'

// The saved YouTube report that the case studies feature.
function useYoutubeCheckId(): string | null {
  const [id, setId] = useState<string | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    loadCaseStudies(controller.signal)
      .then(data => { if (!controller.signal.aborted) setId(data.featured_examples?.find(item => item.kind === 'YouTube')?.check_id ?? null) })
      .catch(() => {})
    return () => controller.abort()
  }, [])
  return id
}

export function StoryFaq() {
  const bench = useBench()
  const youtubeId = useYoutubeCheckId()
  const chatbot = bench
    ? `A chatbot answers from memory and can't run the code. On ${bench.broken} broken steps, one try from an LLM given the code and the error fixed ${percent(bench.plain_fixed, bench.broken)}%. WorksFr, which reads the error and the library's changelog and runs each fix before showing it, fixed ${percent(bench.worksfr_fixed, bench.broken)}% in up to three tries.`
    : "A chatbot answers from memory and can't run the code. WorksFr reads the error and the library's changelog and runs each fix before showing it."
  const items: [string, string, ReactNode][] = [
    ['safe', "Is it safe to run a tutorial's code?", 'Tutorial code runs only inside a Docker container on your machine: no network while steps run, a non-root user, memory, CPU and process limits, and a time limit on each step.'],
    ['chatbot', 'Why not just ask the chatbot I already use?', chatbot],
    ['agent', 'Can my AI coding agent use it?', "Yes. WorksFr comes with an MCP server, and it works with Claude Code today. Other MCP clients haven't been tested yet. In one run, Claude Code on a small model called WorksFr 3 times and handed over only code that ran."],
    ['youtube', 'Can it check a coding video on YouTube?', (
      <>
        Yes. Paste the video link. WorksFr reads the code shown on screen, notes when it appears, and runs each step like any other tutorial.{' '}
        {youtubeId && <Link className="lp-faq-link" to={`/checks/${youtubeId}`}>See a real check of a pandas video.</Link>}
      </>
    )],
    ['check', 'What can I check?', 'Web pages, Jupyter notebooks, GitHub READMEs, Stack Overflow answers, YouTube videos and pasted code, in Python, JavaScript, TypeScript, C and C++.'],
    ['cant-verify', 'What does "Can\'t verify" mean?', "The step needs something the sandbox can't honestly provide, such as an API key, a GPU, the network, a large download, a local file or keyboard input. WorksFr says which one instead of guessing."],
    ['grade', 'Does it grade the tutorial?', 'No. It shows which steps still run, what changed in the library and the fix that ran. An old tutorial can still teach well.'],
    ['where', 'Where does it run?', 'On your own machine, with Docker and your own LLM provider key. WorksFr is open source under the Apache 2.0 licence. This site shows saved reports from real checks.'],
  ]

  return (
    <section className="lp-faq" aria-labelledby="lp-faq-h">
      <h2 id="lp-faq-h">Questions</h2>
      <Accordion type="single" collapsible defaultValue="safe" className="lp-faq-list">
        {items.map(([value, question, answer]) => (
          <AccordionItem value={value} key={value}>
            <AccordionTrigger>{question}</AccordionTrigger>
            <AccordionContent>{answer}</AccordionContent>
          </AccordionItem>
        ))}
      </Accordion>
    </section>
  )
}
