import type { CheckReport, StepReport } from '../api/types'

export type WorkingFormat = 'py' | 'ipynb'
export type WorkingVersion =
  | { ok: true; filename: string; content: string }
  | { ok: false; failing: { step: number; reason: string }[] }

type Lang = 'py' | 'js' | 'ts' | 'c' | 'cpp'
const LANG: Partial<Record<StepReport['kind'], Lang>> = {
  python: 'py', repl: 'py', javascript: 'js', typescript: 'ts', c: 'c', cpp: 'cpp',
}

function slug(title: string | null | undefined): string {
  const s = (title ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 60).replace(/^-+|-+$/g, '')
  return s || 'tutorial'
}

function isPassing(step: StepReport): boolean {
  return step.label === 'works' || step.label === 'deprecated'
    || (step.label === 'broken' && step.verdict === 'fixed')
}

function listVersions(versions: Record<string, string> | undefined): string {
  return Object.entries(versions ?? {}).map(([name, v]) => `${name} ${v}`).join(', ')
}

const PROMPT = /^(>>>|\.\.\.)( |$)/

// shortcut: REPL output lines are dropped, upgrade if a notebook should keep them as outputs
function prepareCode(code: string, repl: boolean, plainPy: boolean): string {
  let lines = code.split('\n')
  if (repl && lines.some((l) => PROMPT.test(l))) {
    lines = lines.filter((l) => PROMPT.test(l)).map((l) => l.slice(4))
  }
  // notebook magics and shell escapes are not valid Python outside a notebook
  if (plainPy) lines = lines.map((l) => (/^\s*[%!]/.test(l) ? `# ${l}` : l))
  return lines.join('\n')
}

export function buildWorkingVersion(report: CheckReport, format: WorkingFormat): WorkingVersion {
  const steps = report.steps ?? []
  const runnable = steps.flatMap((step, i) => {
    const lang = LANG[step.kind]
    return lang && step.label !== 'cant_verify' ? [{ step, lang, n: i + 1 }] : []
  })

  const failing = runnable.filter((r) => !isPassing(r.step)).map((r) => ({
    step: r.n,
    reason: r.step.reason || (r.step.verdict === 'fixed_unverified'
      ? 'The fix was not confirmed by a clean run.' : 'This step does not run.'),
  }))
  if (failing.length) return { ok: false, failing }
  if (!runnable.length) return { ok: false, failing: [{ step: 1, reason: 'No runnable steps to download.' }] }

  const lang = runnable[0].lang
  const mixed = runnable.find((r) => r.lang !== lang)
  // shortcut: one file per language only, upgrade to a zip with one file per language
  if (mixed) {
    return { ok: false, failing: [{ step: mixed.n, reason: 'This tutorial mixes languages, which cannot be joined into one file.' }] }
  }

  const notebook = lang === 'py' && format === 'ipynb'
  const prefix = lang === 'py' ? '# ' : '// '
  const comment = (text: string) => text.split('\n').map((l) => prefix + l).join('\n')

  const fixed = runnable.filter((r) => r.step.verdict === 'fixed').map((r) => r.n)
  const libs = listVersions(report.versions)
  const header = [
    report.title || report.source,
    report.source,
    `Checked by WorksFr on ${report.created_at.slice(0, 10)}`,
    ...(libs ? [`Library versions it ran with: ${libs}`] : []),
    fixed.length
      ? `Steps replaced by fixes that ran clean in the sandbox: ${fixed.join(', ')}`
      : 'No steps needed a fix.',
  ]

  const blocks: string[] = []
  steps.forEach((step, i) => {
    if (step.kind === 'output' || step.kind === 'other') return
    let body: string
    if (step.kind === 'shell') {
      body = notebook
        ? step.original_code.split('\n').map((l) => (l.startsWith('!') ? l : '!' + l)).join('\n')
        : comment(step.original_code)
    } else if (step.label === 'cant_verify') {
      body = `${comment(`Not checked by WorksFr: ${step.reason}`)}\n${prepareCode(step.original_code, step.kind === 'repl', lang === 'py' && !notebook)}`
    } else {
      body = prepareCode(step.verdict === 'fixed' ? step.final_code : step.original_code, step.kind === 'repl', lang === 'py' && !notebook)
    }
    blocks.push(`${comment(`Step ${i + 1}`)}\n${body}`)
  })

  const filename = `${slug(report.title)}.${notebook ? 'ipynb' : lang}`
  if (!notebook) {
    return { ok: true, filename, content: `${comment(header.join('\n'))}\n\n${blocks.join('\n\n')}\n` }
  }
  const cell = (cellType: string, text: string) => ({
    cell_type: cellType,
    metadata: {},
    source: text.split('\n').map((l, i, a) => (i < a.length - 1 ? l + '\n' : l)),
    ...(cellType === 'code' ? { execution_count: null, outputs: [] } : {}),
  })
  const nb = {
    nbformat: 4,
    nbformat_minor: 4,
    metadata: { kernelspec: { display_name: 'Python 3', language: 'python', name: 'python3' } },
    cells: [cell('markdown', header.join('\n\n')), ...blocks.map((b) => cell('code', b))],
  }
  return { ok: true, filename, content: JSON.stringify(nb, null, 1) + '\n' }
}
