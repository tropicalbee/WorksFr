import { readFileSync, writeFileSync, mkdirSync, readdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, URL } from 'node:url'
import process from 'node:process'

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const json = path => JSON.parse(readFileSync(path, 'utf8').replace(/^\uFEFF/, ''))
const site = json(join(frontend, 'src/content/site.json'))
const legal = json(join(frontend, 'src/content/legal.json'))
const esc = value => String(value)
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;')
  .replaceAll("'", '&#39;')
const cell = value => String(value ?? '').replaceAll('|', '\\|').replaceAll('\n', ' ')
const fence = (code, language = '') => {
  const ticks = '`'.repeat(Math.max(3, ...Array.from(String(code).matchAll(/`+/g), m => m[0].length + 1)))
  return `${ticks}${language}\n${code}\n${ticks}`
}
const legalMarkdown = (blocks, showcase) => blocks.filter(block => showcase || block.tag !== 'showcase').map(block => {
  if (block.tag === 'h2') return `## ${block.text}`
  if (block.tag === 'ul') return block.items.map(item => `- ${item}`).join('\n')
  if (block.tag === 'p-code') return `${block.text}\`${block.code}\`${block.after}`
  if (block.tag === 'link') return `${block.text}[${block.label}](${block.href})${block.after}`
  return block.text
}).join('\n\n')

function indexMarkdown(cases) {
  const totals = cases.tutorial_totals
  const agent = cases.agent_test
  return `# WorksFr

Check whether a coding tutorial still runs with today's libraries.

ChatGPT tells you what it thinks will work. WorksFr shows you what actually ran today.

Paste a link or upload a notebook. WorksFr runs each step in a sandbox with today's libraries.

## How it works

- A broken line gets a replacement after a clean sandbox run.
- Compare the tutorial's old pins with the installed versions.
- Each step runs in a sandbox and receives a label.
- Code can be read from video frames and timed.
- Only a real run decides whether a proposed fix works.

Labels: Works, Deprecated, Broken, Can't verify.

## What actually ran

- ${totals.library_breaks} of ${totals.count} tutorials broke on current libraries.
- ${totals.fixed_steps} fixes shown only after they ran clean.
- ${agent.broke + agent.hidden_removed_api} of ${agent.snippets} AI-written snippets were outdated.

${cases.selection}

${cases.reach_note}`
}

function tryMarkdown() {
  return `# Run WorksFr yourself

## Prerequisites

Docker Desktop running, Python 3.12 or newer, Node.js ^20.19.0 or >=22.12.0, Git, and an API key and model name for NVIDIA, Groq or Google Gemini.

## Windows PowerShell

${fence('git clone https://github.com/tropicalbee/WorksFr.git\ncd WorksFr\ndocker build -t worksfr-sandbox sandbox/\ncd backend\npython -m venv .venv\n.venv\\Scripts\\Activate.ps1\npip install -r requirements.txt\nCopy-Item .env.example .env', 'powershell')}

Fill in LLM_<NAME>_API_KEY and LLM_<NAME>_MODEL in backend/.env for at least one provider, then run uvicorn app.main:app --reload.

## macOS or Linux

${fence('git clone https://github.com/tropicalbee/WorksFr.git\ncd WorksFr\ndocker build -t worksfr-sandbox sandbox/\ncd backend\npython -m venv .venv\nsource .venv/bin/activate\npip install -r requirements.txt\ncp .env.example .env', 'sh')}

Fill in the provider fields in backend/.env, then run uvicorn app.main:app --reload.

## Frontend

In a second terminal run:

${fence('cd frontend\nnpm install\nnpm run dev', 'sh')}

Open http://localhost:5173 and paste a tutorial link.

## Bookmarklet

After WorksFr is running, open the bookmarklet section on /try. Drag Send to WorksFr to your bookmarks bar, or copy its link into a new bookmark's URL or location. On a tutorial page, select the bookmark, review the code selection, then choose Check selected code. Allow pop-ups if nothing happens. The bookmarklet works with your local WorksFr.`
}

function reportMarkdown(report) {
  const scores = Object.entries({
    Works: report.score?.works,
    Deprecated: report.score?.deprecated,
    Broken: report.score?.broken,
    "Can't verify": report.score?.cant_verify,
    Fixed: report.score?.fixed,
    'Fixed unverified': report.score?.fixed_unverified,
    Checked: report.score?.checked,
    'Still run': report.score?.still_run,
  }).map(([key, value]) => `- ${key}: ${value}`).join('\n')
  const versions = Object.entries(report.versions || {}).map(([name, version]) => `- ${name}: ${version}`).join('\n') || 'None recorded.'
  const steps = report.steps.map(step => `## Step ${step.idx + 1}

Status: ${step.label || 'Not labelled'}${step.verdict ? `; replacement status: ${step.verdict}` : ''}

${step.reason || ''}

${fence(step.original_code || '', step.kind || '')}${step.final_code && step.final_code !== step.original_code ? `

Replacement (${step.verdict || 'status not recorded'}):

${fence(step.final_code, step.kind || '')}

${step.explanation || ''}` : ''}${step.output ? `

Output:

${fence(step.output)}` : ''}`).join('\n\n')
  return `# ${report.title || report.showcase_label || 'Check report'}

Source: ${report.source}

Checked: ${report.created_at}

## Step counts

${scores}

## Installed library versions

${versions}

${steps}`
}

function htmlHead(route, host) {
  const canonical = host + route.path
  const md = route.path === '/' ? '/index.md' : `${route.path}.md`
  const jsonLd = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'WebPage',
    name: route.title,
    description: route.description,
    url: canonical,
  }).replaceAll('<', '\\u003c').replaceAll('>', '\\u003e').replaceAll('&', '\\u0026')
  return `<!-- site-meta-start -->
<title>${esc(route.title)}</title>
<meta name="description" content="${esc(route.description)}">
<link rel="canonical" href="${esc(canonical)}">
<meta property="og:title" content="${esc(route.title)}">
<meta property="og:description" content="${esc(route.description)}">
<meta property="og:url" content="${esc(canonical)}">
<meta property="og:type" content="website">
<meta property="og:image" content="${esc(host + '/og.png')}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="WorksFr logo">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="${esc(host + '/og.png')}">
<meta name="twitter:title" content="${esc(route.title)}">
<meta name="twitter:description" content="${esc(route.description)}">
<link rel="alternate" type="text/markdown" href="${esc(md)}">
<script type="application/ld+json">${jsonLd}</script>
<!-- site-meta-end -->`
}

export function generate({
  dataDir = join(frontend, 'public/showcase'),
  distDir = join(frontend, 'dist'),
  host = process.env.SITE_HOST || 'https://worksfr-showcase.onrender.com',
  showcase = false,
} = {}) {
  host = new URL(host).origin
  const index = json(join(dataDir, 'index.json'))
  const cases = json(join(dataDir, 'case-studies.json'))
  const checkDir = join(dataDir, 'checks')
  const files = readdirSync(checkDir)
    .filter(name => name.endsWith('.json'))
    .map(name => name.slice(0, -5))
    .sort()
  const available = new Set(files)
  const indexed = index.map(item => item.id)
  for (const id of indexed) {
    if (!available.has(id)) throw new Error(`Indexed report ${id} is missing: ${join(checkDir, `${id}.json`)}`)
  }
  const ids = [...new Set([...indexed, ...files])]
  const reports = ids.map(id => json(join(checkDir, `${id}.json`)))
  const write = (path, content) => {
    const target = join(distDir, path)
    mkdirSync(dirname(target), { recursive: true })
    writeFileSync(target, content, 'utf8')
  }
  const pages = new Map()
  const add = (path, content) => pages.set(path, `${content.trim()}\n`)
  add('index.md', indexMarkdown(cases))
  add('try.md', tryMarkdown())
  add('send.md', '# Send code\n\nReview code sent from a tutorial page to your local WorksFr instance.')
  const rows = cases.tutorials.map(r => [
    `[${cell(r.title)}](/checks/${r.check_id}.md)`, r.checked, r.works, r.broken, r.fixed,
    r.fixed_unverified, r.cant_verify, `[Source](${r.url})`, cell(r.site), cell(r.language),
    cell(r.reach), cell(r.cause_plain || r.cause), cell(r.unverified_reason || ''),
    r.hit_time_limit ? 'Hit the time limit' : '',
  ].join(' | ')).map(row => `| ${row} |`).join('\n')
  add('case-studies.md', `# Case studies

Checked ${cases.run_date}.

${cases.selection}

${cases.reach_note}

An AI answers from memory. We ran ${cases.tutorial_totals.count} real tutorials step by step on today's libraries and show what happened.

${cases.tutorial_totals.cant_verify_steps} steps could not be checked, so they are marked Can't verify with the reason, never guessed. Fixed unverified replacements are counted separately.

| Tutorial | Checked | Works | Broken | Fixed | Fixed unverified | Can't verify | Source | Site | Language | Reach | What broke | Unverified reason | Time limit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- |
${rows}`)
  for (const [name, blocks] of Object.entries(legal)) add(`${name}.md`, `# ${name[0].toUpperCase() + name.slice(1)}\n\n${legalMarkdown(blocks, showcase)}`)
  for (const report of reports) {
    add(`checks/${report.id}.md`, reportMarkdown(report))
  }
  for (const [path, content] of pages) write(path, content)
  const item = (path, title, desc) => `- [${title}](${host}/${path}): ${desc}`
  const lines = [
    '# WorksFr',
    '',
    "> WorksFr checks whether a coding tutorial still runs today. A real sandbox run decides, not the LLM. It supports five languages: Python, JavaScript, TypeScript, C and C++.",
    '',
    '## Product',
    '',
    item('index.md', 'WorksFr', site.home.description), item('try.md', 'Run WorksFr yourself', site.try.description),
    '',
    '## Evidence',
    '',
    item('case-studies.md', 'Case studies', 'Saved tutorial checks and their caveats.'), ...reports.map(r => item(`checks/${r.id}.md`, (r.showcase_label || r.title || r.id).replaceAll(']', '\\]'), 'A saved sandbox check.')),
    '',
    '## Policy',
    '',
    ...['privacy','security','terms'].map(k => item(`${k}.md`, site[k].title, site[k].description)),
    '',
    '## Optional',
    '',
    '- [GitHub repository](https://github.com/tropicalbee/WorksFr): Source code.', '- [README](https://github.com/tropicalbee/WorksFr/blob/main/README.md): Setup and project information.',
  ]
  write('llms.txt', `${lines.join('\n')}\n`)
  write('llms-full.txt', [...pages.values()].join('\n---\n\n'))
  write('robots.txt', `User-agent: *\nAllow: /\nSitemap: ${host}/sitemap.xml\n`)
  const staticRoutes = [
    site.home, site.try, site.privacy, site.security, site.terms,
    ...(!showcase ? [site.send] : []),
  ].map(route => ({ ...route, lastmod: cases.run_date }))
  const reportRoutes = reports.map(r => ({
    path: `/checks/${r.id}`,
    title: `${r.title || r.showcase_label || 'Check report'} \u2014 ${r.id} \u2014 WorksFr`,
    description: `Saved sandbox check: ${r.showcase_label || r.title || r.id}.`,
    lastmod: r.created_at.slice(0, 10),
  }))
  const routes = [...staticRoutes, ...reportRoutes]
  const sitemapEntries = routes.map(r => (
    `  <url><loc>${esc(host + r.path)}</loc>${r.lastmod ? `<lastmod>${esc(r.lastmod)}</lastmod>` : ''}</url>`
  )).join('\n')
  write('sitemap.xml', `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${sitemapEntries}\n</urlset>\n`)
  const template = readFileSync(join(distDir, 'index.html'), 'utf8')
    .replace(/\s*<!-- site-meta-start -->[\s\S]*?<!-- site-meta-end -->/g, '')
    .replace(/\s*<title>[\s\S]*?<\/title>/, '')
    .replace(/<noscript data-site-summary>[\s\S]*?<\/noscript>/g, '')
  // /send is a local-only client route, but its shell must still resolve on the showcase.
  const htmlRoutes = [...routes, ...(showcase ? [site.send] : [])]
  for (const route of htmlRoutes) {
    const tags = htmlHead(route, host)
    const summary = `<div id="root"></div><noscript data-site-summary><h1>${esc(route.title)}</h1><p>${esc(route.description)}</p></noscript>`
    const html = template.replace('</head>', `${tags}\n</head>`)
      .replace('<div id="root"></div>', summary)
    write(route.path === '/' ? 'index.html' : `${route.path.slice(1)}/index.html`, html)
  }
  write('404.html', '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Page not found — WorksFr</title></head><body><main><h1>Page not found</h1><p>This address does not exist.</p><a href="/">Go home</a></main></body></html>\n')
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) generate({ showcase: process.argv.includes('--showcase') })
