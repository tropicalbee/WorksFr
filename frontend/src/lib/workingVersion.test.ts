import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { CheckReport, StepReport } from '../api/types'
import { buildWorkingVersion } from './workingVersion'

const step = (o: Partial<StepReport>): StepReport => ({
  idx: 0, kind: 'python', original_code: 'print(1)', final_code: 'print(1)', label: 'works',
  reason: '', output: '', low_confidence: false, ...o,
}) as StepReport
const report = (steps: StepReport[], o: Record<string, unknown> = {}): CheckReport => ({
  id: 'x', source_kind: 'url', date_source: 'unknown', source: 'https://example.test/t', title: 'My Tutorial!', status: 'done',
  created_at: '2026-11-25T17:59:45+00:00', versions: { pandas: '3.1.1' }, steps, ...o,
}) as CheckReport

const fixedStep = step({ label: 'broken', verdict: 'fixed', original_code: 'bad()', final_code: 'good()' })

describe('buildWorkingVersion', () => {
  it('builds an exact .py with fixes, shell comments, and drops output', () => {
    const r = buildWorkingVersion(report([
      step({ kind: 'shell', original_code: 'pip install pandas' }),
      fixedStep,
      step({ kind: 'output', original_code: '1' }),
    ]), 'py')
    expect(r).toEqual({
      ok: true,
      filename: 'my-tutorial.py',
      content: [
        '# My Tutorial!', '# https://example.test/t', '# Checked by WorksFr on 2026-11-25',
        '# Library versions it ran with: pandas 3.1.1',
        '# Steps replaced by fixes that ran clean in the sandbox: 2', '',
        '# Step 1', '# pip install pandas', '', '# Step 2', 'good()', '',
      ].join('\n'),
    })
  })

  it('builds a valid ipynb', () => {
    const r = buildWorkingVersion(report([
      step({ kind: 'shell', original_code: 'pip install pandas' }), fixedStep,
    ]), 'ipynb')
    if (!r.ok) throw new Error('expected ok')
    expect(r.filename).toBe('my-tutorial.ipynb')
    const nb = JSON.parse(r.content)
    expect(nb.nbformat).toBe(4)
    expect(nb.cells.map((c: { cell_type: string }) => c.cell_type)).toEqual(['markdown', 'code', 'code'])
    expect(nb.cells[0].source.join('')).toContain('Checked by WorksFr on 2026-11-25')
    expect(nb.cells[1].source.join('')).toBe('# Step 1\n!pip install pandas')
    expect(nb.cells[2].source.join('')).toBe('# Step 2\ngood()')
  })

  it('blocks on fixed_unverified and failed steps and lists them', () => {
    const r = buildWorkingVersion(report([
      step({}),
      step({ label: 'broken', verdict: 'fixed_unverified', reason: 'boom' }),
      step({ label: 'broken', verdict: 'failed', reason: 'bang' }),
    ]), 'py')
    expect(r).toEqual({ ok: false, failing: [{ step: 2, reason: 'boom' }, { step: 3, reason: 'bang' }] })
  })

  it('keeps cant-verify steps with a comment and does not block', () => {
    const r = buildWorkingVersion(report([
      step({}), step({ label: 'cant_verify', reason: 'needs an API key', original_code: 'call()' }),
    ]), 'py')
    if (!r.ok) throw new Error('expected ok')
    expect(r.content).toContain('# Step 2\n# Not checked by WorksFr: needs an API key\ncall()')
  })

  it('cleans cant-verify REPL prompts and magics like other steps', () => {
    const repl = step({ kind: 'repl', label: 'cant_verify', reason: 'needs a key', original_code: '>>> call()\nresult' })
    const magic = step({ label: 'cant_verify', reason: 'needs a key', original_code: '!pip install x\ncall()' })
    const py = buildWorkingVersion(report([step({}), repl, magic]), 'py')
    const nb = buildWorkingVersion(report([step({}), magic]), 'ipynb')
    if (!py.ok || !nb.ok) throw new Error('expected ok')
    expect(py.content).toContain('# Step 2\n# Not checked by WorksFr: needs a key\ncall()\n')
    expect(py.content).not.toMatch(/>>>|result/)
    expect(py.content).toContain('# !pip install x\ncall()')
    expect(JSON.parse(nb.content).cells[2].source.join('')).toContain('!pip install x\ncall()')
  })

  it('gives .js with // comments and npm versions', () => {
    const r = buildWorkingVersion(report(
      [step({ kind: 'shell', original_code: 'npm i left-pad' }), step({ kind: 'javascript', original_code: 'go()' })],
      { versions: { 'left-pad': '1.3.0' } },
    ), 'py')
    if (!r.ok) throw new Error('expected ok')
    expect(r.filename).toBe('my-tutorial.js')
    expect(r.content).toContain('// Library versions it ran with: left-pad 1.3.0')
    expect(r.content).toContain('// Step 1\n// npm i left-pad\n\n// Step 2\ngo()')
  })

  it('uses nbformat_minor 4 so cells need no id', () => {
    const r = buildWorkingVersion(report([step({})]), 'ipynb')
    if (!r.ok) throw new Error('expected ok')
    expect(JSON.parse(r.content).nbformat_minor).toBe(4)
  })

  it('strips REPL prompts and output', () => {
    const repl = step({ kind: 'repl', original_code: '>>> x = 1\n>>> for i in [1]:\n...     print(i)\n1' })
    const r = buildWorkingVersion(report([repl]), 'py')
    if (!r.ok) throw new Error('expected ok')
    expect(r.content).toContain('# Step 1\nx = 1\nfor i in [1]:\n    print(i)\n')
  })

  it('comments magics in .py and keeps them in .ipynb', () => {
    const magic = step({ original_code: '%matplotlib inline\n!ls\nprint(1)' })
    const py = buildWorkingVersion(report([magic]), 'py')
    const nb = buildWorkingVersion(report([magic]), 'ipynb')
    if (!py.ok || !nb.ok) throw new Error('expected ok')
    expect(py.content).toContain('# %matplotlib inline\n# !ls\nprint(1)')
    expect(JSON.parse(nb.content).cells[1].source.join('')).toContain('%matplotlib inline\n!ls')
  })

  it('refuses mixed languages', () => {
    const r = buildWorkingVersion(report([step({}), step({ kind: 'javascript' })]), 'py')
    expect(r.ok).toBe(false)
    if (!r.ok) expect(r.failing[0].reason).toMatch(/mixes languages/)
  })

  it('slugs filenames', () => {
    const name = (title: string | null) => {
      const r = buildWorkingVersion(report([step({})], { title }), 'py')
      return r.ok ? r.filename : ''
    }
    expect(name(null)).toBe('tutorial.py')
    expect(name('!!!')).toBe('tutorial.py')
    expect(name('  Hello,   World 2 ')).toBe('hello-world-2.py')
    expect(name('a'.repeat(80))).toBe('a'.repeat(60) + '.py')
  })

  it('handles a real showcase report', () => {
    const real = JSON.parse(readFileSync('public/showcase/checks/31850927692f4f21b317bee8a572e094.json', 'utf8'))
    const r = buildWorkingVersion(real, 'py')
    if (!r.ok) throw new Error('expected ok')
    expect(r.content).toContain('pd.concat([a, b])')
    expect(r.content).not.toContain('a.append(b)')
  })
})
