import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, it } from 'vitest'

it('builds visible real home content with saved cases, recent checks and consistent metadata', () => {
  const dist = resolve('..', '.scratch', `seo-render-test-${Date.now()}`)
  mkdirSync(dist, { recursive: true })
  writeFileSync(resolve(dist, 'index.html'), '<html><head><title>Template</title></head><body><div id="root"></div><noscript>Keep this summary</noscript></body></html>')
  execFileSync(process.execPath, ['--input-type=module', '-e',
    "import { generate } from './scripts/build-markdown.mjs'; import { prerenderHome } from './scripts/prerender-home.mjs'; const distDir = process.argv[1]; generate({distDir, showcase:true}); await prerenderHome({distDir, showcase:true});", dist], { cwd: resolve('.'), stdio: 'pipe' })
  const html = readFileSync(resolve(dist, 'index.html'), 'utf8')
  const document = new DOMParser().parseFromString(html, 'text/html')
  const root = document.querySelector('#root')!
  expect(root.querySelector('h1')?.textContent).toContain('Check whether a coding tutorial still runs')
  const cases = JSON.parse(readFileSync('public/showcase/case-studies.json', 'utf8'))
  for (const row of cases.tutorials) expect(root.textContent).toContain(row.title)
  const recent = JSON.parse(readFileSync('public/showcase/index.json', 'utf8'))
  expect(root.textContent).toContain(recent[0].showcase_label || recent[0].title)
  expect(root.textContent!.split(/\s+/).length).toBeGreaterThan(200)
  expect(document.querySelector('noscript')?.textContent).toContain('WorksFr')
  const title = 'WorksFr: check if a coding tutorial still runs'
  expect(document.title).toBe(title)
  expect(document.querySelector('meta[property="og:title"]')?.getAttribute('content')).toBe(title)
  expect(document.querySelector('meta[name="twitter:title"]')?.getAttribute('content')).toBe(title)
  expect(document.querySelector('script[type="application/ld+json"]')?.textContent).toContain(title)
  expect(JSON.parse(document.querySelector('#home-seed')!.textContent!).caseStudies).toEqual(cases)
}, 60000)
// @vitest-environment jsdom
