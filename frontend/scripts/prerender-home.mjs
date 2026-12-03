import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import process from 'node:process'
import { createServer } from 'vite'

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), '..')

export async function prerenderHome({
  distDir = join(frontend, 'dist'), dataDir = join(frontend, 'public/showcase'), showcase = false,
} = {}) {
  const read = name => JSON.parse(readFileSync(join(dataDir, name), 'utf8').replace(/^\uFEFF/, ''))
  const seed = { caseStudies: read('case-studies.json'), checks: read('index.json'), loadedAt: Date.now() }
  const previousMode = process.env.VITE_SHOWCASE
  const previousWindow = globalThis.window
  process.env.VITE_SHOWCASE = showcase ? '1' : '0'
  // These hooks only read first-render media/scroll state; effects never run during SSR.
  globalThis.window = { scrollY: 0, matchMedia: () => ({ matches: false }) }
  let server
  try {
    server = await createServer({
      root: frontend, server: { middlewareMode: true, watch: null }, appType: 'custom',
    })
    const { renderHome } = await server.ssrLoadModule('/scripts/render-home.tsx')
    const markup = renderHome(seed, showcase)
    const path = join(distDir, 'index.html')
    const html = readFileSync(path, 'utf8')
    if (!html.includes('<div id="root"></div>')) throw new Error('Expected an empty built home root')
    const data = JSON.stringify(seed).replaceAll('<', '\\u003c').replaceAll('>', '\\u003e').replaceAll('&', '\\u0026')
    const output = html.replace('<div id="root"></div>',
      `<div id="root" data-prerendered="home">${markup}</div><script id="home-seed" type="application/json">${data}</script>`)
    writeFileSync(path, output, 'utf8')
    return markup
  } finally {
    await server?.close()
    if (previousWindow === undefined) delete globalThis.window
    else globalThis.window = previousWindow
    if (previousMode === undefined) delete process.env.VITE_SHOWCASE
    else process.env.VITE_SHOWCASE = previousMode
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await prerenderHome({ showcase: process.argv.includes('--showcase') })
}
