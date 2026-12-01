// @vitest-environment jsdom

import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { createCheck } from '@/api/checkSource'
import { CheckForm } from './CheckForm'

vi.mock('@/api/checkSource', () => ({ createCheck: vi.fn(), isShowcase: false }))

let root: ReturnType<typeof createRoot> | undefined

afterEach(() => {
  act(() => root?.unmount())
  vi.unstubAllGlobals()
})

it.each([
  ['url', 'The submission could not be read. Try a different source.'],
  ['notebook', 'The notebook exceeds the upload size limit. Upload a smaller notebook.'],
] as const)('shows the backend detail for a %s submission', async (kind, detail) => {
  vi.mocked(createCheck).mockResolvedValueOnce(Response.json({ detail }, { status: 422 }))
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const host = document.createElement('div')
  document.body.append(host)
  root = createRoot(host)
  await act(async () => root?.render(<MemoryRouter><CheckForm /></MemoryRouter>))
  if (kind === 'url') {
    const input = host.querySelector<HTMLInputElement>('input[type=text]')!
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    await act(async () => {
      setValue.call(input, 'https://example.test/tutorial')
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await act(async () => host.querySelector<HTMLButtonElement>('button[type=submit]')?.click())
  } else {
    const input = host.querySelector<HTMLInputElement>('input[type=file]')!
    Object.defineProperty(input, 'files', { value: [new File(['bad'], 'tutorial.ipynb')] })
    await act(async () => input.dispatchEvent(new Event('change', { bubbles: true })))
  }
  expect(createCheck).toHaveBeenLastCalledWith(kind, expect.anything())
  expect(host.querySelector('[role=alert]')?.textContent).toBe(detail)
})
