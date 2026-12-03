import { describe, expect, it } from 'vitest'
import { existsSync, readFileSync, mkdirSync, copyFileSync, readdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { generate } from '../../scripts/build-markdown.mjs'

const root = resolve('..', '.scratch', `site-md-tests-${Date.now()}`)
const data = resolve(root, 'showcase')
const dist = resolve(root, 'dist')
mkdirSync(resolve(data, 'checks'), { recursive: true })
mkdirSync(dist, { recursive: true })
for (const name of ['index.json', 'case-studies.json']) copyFileSync(resolve('public/showcase', name), resolve(data, name))
for (const name of readdirSync('public/showcase/checks')) copyFileSync(resolve('public/showcase/checks', name), resolve(data, 'checks', name))
writeFileSync(resolve(dist, 'index.html'), '<html><head><title>Template</title></head><body><div id="root"></div></body></html>')
const read = (name: string) => readFileSync(resolve(dist, name), 'utf8')

describe('Render report rewrites', () => {
  it('rewrites every production client route and saved report without a catch-all', () => {
    const config = readFileSync(resolve('..', 'render.yaml'), 'utf8')
    const index = JSON.parse(readFileSync(resolve('public/showcase/index.json'), 'utf8')) as { id: string }[]
    const routes = [...config.matchAll(/- type: rewrite\s+source: ([^\r\n]+)\s+destination: ([^\r\n]+)/g)]
    const checks = routes.filter(route => route[1].startsWith('/checks/'))
    expect(checks.map(route => route[1]).sort()).toEqual(index.map(item => `/checks/${item.id}`).sort())
    expect(routes.some(route => route[1] === '/*')).toBe(false)
    const app = readFileSync(resolve('src/App.tsx'), 'utf8')
    const clientRoutes = [...app.matchAll(/<Route path="([^"]+)"/g)].map(match => match[1])
      .filter(path => path !== '/' && path !== '/checks/:id' && path !== '/preview/report')
    for (const path of clientRoutes) expect(routes.some(route => route[1] === path && route[2] === `${path}/index.html`)).toBe(true)
    expect(config).toContain('value: camera=(), microphone=(), geolocation=()')
    for (const route of checks) {
      expect(route[2]).toBe(`${route[1]}/index.html`)
    }
  })
})

describe('site generation', () => {
  it('generates linked files, counts, metadata and responds to changed inputs', () => {
    generate({ dataDir: data, distDir: dist })
    expect(read('privacy.md')).not.toContain('This site is a static showcase.')
    const index = JSON.parse(readFileSync(resolve(data, 'index.json'), 'utf8'))
    const cases = JSON.parse(readFileSync(resolve(data, 'case-studies.json'), 'utf8'))
    for (const match of read('llms.txt').matchAll(/\]\((https:\/\/[^)]+)\)/g)) {
      const url = new URL(match[1])
      if (url.hostname === 'worksfr-showcase.onrender.com') expect(existsSync(resolve(dist, `.${url.pathname}`))).toBe(true)
    }
    for (const row of cases.tutorials) expect(read('case-studies.md')).toContain(`| ${row.checked} | ${row.works} | ${row.broken} | ${row.fixed} | ${row.fixed_unverified} | ${row.cant_verify} |`)
    const caseMarkdown = read('case-studies.md')
    expect(caseMarkdown).toContain(`An AI answers from memory. We ran ${cases.tutorial_totals.count} real tutorials step by step on today's libraries and show what happened.`)
    expect(caseMarkdown).toContain(`${cases.tutorial_totals.cant_verify_steps} steps could not be checked, so they are marked Can't verify with the reason, never guessed.`)
    expect(caseMarkdown).toContain('Fixed unverified replacements are counted separately')
    for (const row of cases.tutorials) {
      expect(caseMarkdown).toContain(`[Source](${row.url}) | ${row.site} | ${row.language} | ${row.reach} | ${row.cause_plain || row.cause} | ${row.unverified_reason || ''} | ${row.hit_time_limit ? 'Hit the time limit' : ''} |`)
    }
    const titles = new Set<string>()
    for (const path of ['', 'try', 'privacy', 'security', 'terms', 'send', ...index.map((x: { id: string }) => `checks/${x.id}`)]) {
      const html = read(path ? `${path}/index.html` : 'index.html')
      expect(html).toContain('<meta property="og:image" content="https://worksfr-showcase.onrender.com/og.png">')
      expect(html).toContain('<meta property="og:image:width" content="1200">')
      expect(html).toContain('<meta property="og:image:height" content="630">')
      expect(html).toContain('<meta property="og:image:alt" content="WorksFr logo">')
      expect(html).toContain('<meta name="twitter:image" content="https://worksfr-showcase.onrender.com/og.png">')
      expect(html).toContain('<meta name="twitter:card" content="summary_large_image">')
      const title = html.match(/<title>(.*?)<\/title>/)?.[1]
      expect(title).toBeTruthy()
      expect(titles.has(title!)).toBe(false)
      titles.add(title!)
      for (const tag of ['name="description"', 'rel="canonical"', 'property="og:title"', 'name="twitter:card"', 'type="text/markdown"', '<noscript data-site-summary>']) expect(html).toContain(tag)
    }
    for (const item of index) {
      const report = JSON.parse(readFileSync(resolve(data, 'checks', `${item.id}.json`), 'utf8'))
      const md = read(`checks/${item.id}.md`)
      for (const [key, label] of Object.entries({ works: 'Works', deprecated: 'Deprecated', broken: 'Broken', cant_verify: "Can't verify", fixed: 'Fixed', fixed_unverified: 'Fixed unverified', checked: 'Checked', still_run: 'Still run' })) expect(md).toContain(`- ${label}: ${report.score[key]}`)
      for (const step of report.steps) expect(md).toContain(step.original_code)
    }
    const first = index[0].id
    const file = resolve(data, 'checks', `${first}.json`)
    const report = JSON.parse(readFileSync(file, 'utf8'))
    report.score.works = 98765
    writeFileSync(file, JSON.stringify(report))
    report.title = '<script>alert(1)</script>'
    writeFileSync(file, JSON.stringify(report))
    generate({ dataDir: data, distDir: dist, host: 'https://example.org' })
    expect(read(`checks/${first}.md`)).toContain('- Works: 98765')
    expect(read(`checks/${first}/index.html`)).not.toContain('<script>alert(1)</script>')
    expect(read(`checks/${first}/index.html`)).toContain('&lt;script&gt;')
    expect(read('llms.txt')).toContain('https://example.org/index.md')
    expect(read('index.html')).toContain('<meta property="og:image" content="https://example.org/og.png">')
    expect(read('index.html')).toContain('<meta name="twitter:image" content="https://example.org/og.png">')
    for (const name of ['sitemap.xml', 'llms.txt']) expect(read(name)).not.toContain('google209bcbb2945dfe5e.html')
    expect(read('index.html').match(/<title>/g)).toHaveLength(1)
    expect(read('index.html').match(/name="description"/g)).toHaveLength(1)
    expect(read('index.html').match(/<noscript/g)).toHaveLength(1)
    generate({ dataDir: data, distDir: dist, showcase: true })
    expect(read('sitemap.xml')).not.toContain('/send</loc>')
    expect(read('privacy.md')).toContain('This site is a static showcase.')
    // Generating twice is slow under full-suite load; the default 5 s timeout is too tight.
  }, 20000)
  it('discovers unindexed reports and avoids duplicates when indexed', () => {
    const indexPath = resolve(data, 'index.json')
    const index = JSON.parse(readFileSync(indexPath, 'utf8'))
    const original = JSON.parse(readFileSync(resolve(data, 'checks', `${index[0].id}.json`), 'utf8'))
    const id = 'extra-report-test'
    const extra = { ...original, id, title: 'Additional report' }
    writeFileSync(resolve(data, 'checks', `${id}.json`), JSON.stringify(extra))
    generate({ dataDir: data, distDir: dist })
    expect(read(`checks/${id}.md`)).toContain('# Additional report')
    expect(read(`checks/${id}/index.html`)).toContain('Additional report')
    expect(read('llms.txt')).toContain(`/checks/${id}.md`)
    expect(read('sitemap.xml')).toContain(`/checks/${id}</loc>`)
    index.push({ ...index[0], id })
    writeFileSync(indexPath, JSON.stringify(index))
    generate({ dataDir: data, distDir: dist })
    expect(read('llms.txt').split(`/checks/${id}.md`)).toHaveLength(2)
    expect(read('sitemap.xml').split(`/checks/${id}</loc>`)).toHaveLength(2)
    index.push({ ...index[0], id: 'missing-report-test' })
    writeFileSync(indexPath, JSON.stringify(index))
    expect(() => generate({ dataDir: data, distDir: dist })).toThrow(/missing-report-test/)
  }, 20000)

})
