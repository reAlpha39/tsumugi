import { beforeEach } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createRef } from 'react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { line } from '../../test/factories'
import { mockViewport } from '../../test/viewport'
import type { AutofixResult, LineOut } from '../../types'
import { LineGrid, type LineGridHandle } from './LineGrid'
import { findToast, mountToaster } from '../../test/toast'

const FILTERS = {}

async function renderGrid(
  lines: LineOut[],
  refreshOrProps: (() => void) | Partial<React.ComponentProps<typeof LineGrid>> = () => {},
  extraProps: Partial<React.ComponentProps<typeof LineGrid>> = {},
  rowHeight = 64,
) {
  const refresh = typeof refreshOrProps === 'function' ? refreshOrProps : () => {}
  const gridProps = typeof refreshOrProps === 'function' ? extraProps : refreshOrProps
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: lines.length, items: lines })
  mockViewport(1000, 800, rowHeight)
  const view = render(
    <MemoryRouter>
      <Routes>
        <Route element={<Outlet context={{ refresh }} />}>
          <Route
            index
            element={
              <div style={{ height: 800 }}>
                <LineGrid slug="s" filters={FILTERS} searching={null} drafts={{}} onOpen={() => {}} onVisibleChange={() => {}} initialRect={{ width: 1000, height: 800 }} {...gridProps} />
              </div>
            }
          />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
  await screen.findAllByText(/原文|\[\[T/)
  return view
}

const boxes = () => Array.from(document.querySelectorAll<HTMLElement>('[data-index] button'))

test('a row shows id, speakers and agent note', async () => {
  await renderGrid([line(9355, { speaker_raw: '愛佳', speaker_en: 'Aika', last_stage: 'fluency' })])
  expect(screen.getByText('#9355')).toBeInTheDocument()
  expect(screen.getByText('愛佳')).toBeInTheDocument()
  expect(screen.getByText('Aika')).toBeInTheDocument()
  expect(screen.getByText('Fluency rewrote')).toBeInTheDocument()
})
test('missing English name and draft are shown', async () => {
  await renderGrid([line(0, { speaker_raw: '愛佳', speaker_en: null, translation: 'Old' })], { drafts: { 0: 'New' } })
  expect(screen.getByText('No English name')).toBeInTheDocument()
  expect(screen.getByText('New')).toBeInTheDocument()
  expect(screen.getByText('Unsaved edit')).toBeInTheDocument()
})
test('click, double click and Enter open the row', async () => {
  const onOpen = vi.fn(); const l = line(0)
  await renderGrid([l], { onOpen })
  await userEvent.click(boxes()[0]); expect(onOpen).toHaveBeenLastCalledWith(l, false)
  await userEvent.dblClick(boxes()[0]); expect(onOpen).toHaveBeenLastCalledWith(l, true)
  boxes()[0].focus(); await userEvent.keyboard('{Enter}'); expect(onOpen).toHaveBeenLastCalledWith(l, true)
  expect(screen.queryByRole('textbox')).toBeNull(); expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
})
test('search highlights the match and shows the scene', async () => {
  await renderGrid([line(0, { source: '当主 原文', file_path: 'scene.ks' })], { searching: '当主' })
  expect(screen.getByText('scene.ks')).toBeInTheDocument()
  // a long scene name ends in an ellipsis inside its column instead of running into the English
  expect(screen.getByText('scene.ks')).toHaveClass('truncate')
  expect(screen.getByText('scene.ks')).toHaveAttribute('title', 'scene.ks')
  expect(screen.getByText('当主').tagName).toBe('MARK')
})
const altQ = { altKey: true, code: 'KeyQ', key: 'q' }
const warn = (id: number, overrides: Partial<LineOut> = {}) => line(id, { qc_status: 'warning', ...overrides })

test('Alt+Q fixes a line with QC issues, shows the new text and refreshes the rail', async () => {
  const fixedLine = { ...line(0), translation: 'Fixed EN0', qc_status: 'clean' as const }
  const autofix = vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: fixedLine, outcome: 'fixed', note: null })
  const onLineChange = vi.fn()
  const refresh = vi.fn()
  await renderGrid([warn(0)], refresh, { onLineChange })
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(autofix).toHaveBeenCalledWith('s', 0)
  expect(await screen.findByText('Fixed EN0')).toBeInTheDocument()
  expect(onLineChange).toHaveBeenCalledWith(fixedLine)
  expect(refresh).toHaveBeenCalledTimes(1)
})

test('Alt+Q with a kept outcome shows a muted status message, not the error alert, and refreshes the rail', async () => {
  const kept = warn(0, { translation: 'Same' })
  const autofix = vi.spyOn(api, 'autofixLine').mockResolvedValue({
    line: kept,
    outcome: 'kept',
    note: 'Kept the old text. Still open: Too long for box',
  })
  const refresh = vi.fn()
  await renderGrid([warn(0, { translation: 'Same' })], refresh)
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(autofix).toHaveBeenCalledWith('s', 0)
  const status = await screen.findByRole('status')
  expect(status).toHaveTextContent('Auto-fix: Kept the old text. Still open: Too long for box')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(refresh).toHaveBeenCalledTimes(1)
})

test.each([null, ''])('Alt+Q with a kept outcome and a %j note says the old text was kept', async (note) => {
  vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note })
  await renderGrid([warn(0)])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  const status = await screen.findByRole('status')
  expect(status).toHaveTextContent(/^Auto-fix kept the old text\.$/)
})

test('a failed Alt+Q keeps the red alert and shows no status message', async () => {
  vi.spyOn(api, 'autofixLine').mockRejectedValue(new api.ApiError(502, { detail: 'runner down' }))
  await renderGrid([warn(0)])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not auto-fix the line. runner down')
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('the kept message clears on the next action', async () => {
  vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'nothing better' })
  vi.spyOn(api, 'retranslateLine').mockResolvedValue({ ...line(0), translation: 'EN0', status: 'drafted' })
  await renderGrid([warn(0)])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(await screen.findByRole('status')).toHaveTextContent('Auto-fix: nothing better')
  await userEvent.keyboard('{Alt>}r{/Alt}')
  expect(await screen.findByText('EN0')).toBeInTheDocument()
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('Alt+Q ignores a clean row', async () => {
  const autofix = vi.spyOn(api, 'autofixLine')
  await renderGrid([line(0, { qc_status: 'clean' })])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(autofix).not.toHaveBeenCalled()
})

test('Alt+Q ignores an orphaned row even when the key reaches the grid handler', async () => {
  const autofix = vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: null })
  const { container } = await renderGrid([warn(0, { status: 'orphaned', ordinal: -1 })])
  expect(screen.queryByRole('textbox')).toBeNull()
  const row = container.querySelector('[data-index="0"]')
  expect(row).not.toBeNull()
  fireEvent.keyDown(row!, altQ)
  expect(autofix).not.toHaveBeenCalled()
})

test('a second Alt+Q while the first call is pending calls autofixLine once, and a new one works after it resolves', async () => {
  let resolveFirst!: (res: AutofixResult) => void
  const first = new Promise<AutofixResult>((res) => {
    resolveFirst = res
  })
  const autofix = vi
    .spyOn(api, 'autofixLine')
    .mockReturnValueOnce(first)
    .mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'again' })
  await renderGrid([warn(0)])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(autofix).toHaveBeenCalledTimes(1)

  await act(async () => {
    resolveFirst({ line: warn(0), outcome: 'kept', note: 'first' })
  })
  expect(await screen.findByRole('status')).toHaveTextContent('Auto-fix: first')

  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(autofix).toHaveBeenCalledTimes(2)
  expect(await screen.findByText('Auto-fix: again')).toBeInTheDocument()
})

test('a failed Alt+Q frees the line, so a later Alt+Q on it calls again', async () => {
  const autofix = vi
    .spyOn(api, 'autofixLine')
    .mockRejectedValueOnce(new api.ApiError(502, { detail: 'runner down' }))
    .mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'second try' })
  await renderGrid([warn(0)])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(await screen.findByRole('alert')).toHaveTextContent('runner down')
  expect(autofix).toHaveBeenCalledTimes(1)

  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(autofix).toHaveBeenCalledTimes(2)
  expect(await screen.findByText('Auto-fix: second try')).toBeInTheDocument()
})

test('a held Alt+Q still has its default action prevented', async () => {
  vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'x' })
  await renderGrid([warn(0)])
  const notPrevented = fireEvent.keyDown(boxes()[0], { ...altQ, repeat: true })
  expect(notPrevented).toBe(false)
})

test('a held Alt+Q (a repeating keydown) is ignored', async () => {
  const autofix = vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'x' })
  await renderGrid([warn(0)])
  fireEvent.keyDown(boxes()[0], { ...altQ, repeat: true })
  expect(autofix).not.toHaveBeenCalled()
})

test('the handle auto-fixes a line by the grid\'s own path, and an Alt+Q for it while that call is pending calls once', async () => {
  let resolveFirst!: (res: AutofixResult) => void
  const first = new Promise<AutofixResult>((res) => {
    resolveFirst = res
  })
  const autofix = vi.spyOn(api, 'autofixLine').mockReturnValueOnce(first)
  const handle = createRef<LineGridHandle>()
  const refresh = vi.fn()
  await renderGrid([warn(0)], refresh, { ref: handle })
  let started!: Promise<void>
  act(() => {
    started = handle.current!.autofix(warn(0))
  })
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  await act(async () => void (await handle.current!.autofix(warn(0))))
  expect(autofix).toHaveBeenCalledTimes(1)

  await act(async () => {
    resolveFirst({ line: { ...warn(0), translation: 'Fixed EN0', qc_status: 'clean' }, outcome: 'fixed', note: null })
    await started
  })
  expect(await screen.findByText('Fixed EN0')).toBeInTheDocument()
  expect(refresh).toHaveBeenCalledTimes(1)
})

test('the grid reports the lines with an auto-fix in flight, and frees them when the call ends, fails or is kept', async () => {
  let resolveFirst!: (res: AutofixResult) => void
  const first = new Promise<AutofixResult>((res) => {
    resolveFirst = res
  })
  vi.spyOn(api, 'autofixLine')
    .mockReturnValueOnce(first)
    .mockRejectedValueOnce(new api.ApiError(502, { detail: 'runner down' }))
  const reports: number[][] = []
  const onAutofixingChange = (ids: ReadonlySet<number>) => reports.push([...ids])
  await renderGrid([warn(0)], { onAutofixingChange })
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(reports).toEqual([[0]])

  await act(async () => {
    resolveFirst({ line: warn(0), outcome: 'kept', note: 'first' })
  })
  await waitFor(() => expect(reports).toEqual([[0], []]))

  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(await screen.findByRole('alert')).toHaveTextContent('runner down')
  expect(reports).toEqual([[0], [], [0], []])
})

test('a call that gives a report callback says its result there and raises no grid banner', async () => {
  vi.spyOn(api, 'autofixLine')
    .mockResolvedValueOnce({ line: warn(0), outcome: 'kept', note: 'nothing better' })
    .mockRejectedValueOnce(new api.ApiError(502, { detail: 'runner down' }))
    .mockResolvedValueOnce({ line: { ...warn(0), qc_status: 'clean' }, outcome: 'fixed', note: null })
  const handle = createRef<LineGridHandle>()
  const refresh = vi.fn()
  await renderGrid([warn(0)], refresh, { ref: handle })
  const report = vi.fn()

  await act(async () => handle.current!.autofix(warn(0), report))
  expect(report.mock.calls).toEqual([[null], [{ kind: 'kept', text: 'Auto-fix: nothing better' }]])
  report.mockClear()
  await act(async () => handle.current!.autofix(warn(0), report))
  expect(report.mock.calls).toEqual([[null], [{ kind: 'failed', text: 'Could not auto-fix the line. runner down' }]])
  report.mockClear()
  await act(async () => handle.current!.autofix(warn(0), report))
  expect(report.mock.calls).toEqual([[null]]) // a fixed line needs no message
  expect(refresh).toHaveBeenCalledTimes(2) // the kept and the fixed call put a line in the grid; the failed one did not
  expect(screen.queryByRole('status')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

test('a call with a report callback still clears the grid banners of an earlier action', async () => {
  vi.spyOn(api, 'autofixLine')
    .mockResolvedValueOnce({ line: warn(0), outcome: 'kept', note: 'old news' })
    .mockResolvedValueOnce({ line: warn(0), outcome: 'kept', note: 'new' })
  const handle = createRef<LineGridHandle>()
  await renderGrid([warn(0)], { ref: handle })
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}q{/Alt}')
  expect(await screen.findByRole('status')).toHaveTextContent('old news')

  await act(async () => handle.current!.autofix(warn(0), () => {}))
  expect(screen.queryByRole('status')).toBeNull()
})

test.each([64, 140])('Alt+Down focuses the next row with measured height %i', async (height) => {
  await renderGrid([line(0), line(1)], {}, {}, height)
  const [first, second] = boxes()
  first.focus()
  await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
  expect(second).toHaveFocus()
})

test('retranslate failure shows the reason', async () => {
  vi.spyOn(api, 'retranslateLine').mockRejectedValue(new api.ApiError(409, { detail: 'no draft runner' }))
  await renderGrid([line(0)])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}r{/Alt}')
  expect(await findToast()).toHaveTextContent('no draft runner')
})

test('unsaved drafts block row shortcuts', async () => {
  const retranslate = vi.spyOn(api, 'retranslateLine')
  const autofix = vi.spyOn(api, 'autofixLine')
  await renderGrid([warn(0)], { drafts: { 0: 'Unsaved' } })
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}r{/Alt}{Alt>}q{/Alt}')
  expect(retranslate).not.toHaveBeenCalled()
  expect(autofix).not.toHaveBeenCalled()
})

test('reports loaded rows and total', async () => {
  const onVisibleChange = vi.fn(); const onTotalChange = vi.fn()
  const rows = [line(0), line(1)]
  await renderGrid(rows, { onVisibleChange, onTotalChange })
  expect(onVisibleChange).toHaveBeenLastCalledWith(rows)
  expect(onTotalChange).toHaveBeenLastCalledWith(2)
})

test('unparseable source blocks both row shortcuts', async () => {
  const retranslate = vi.spyOn(api, 'retranslateLine')
  const autofix = vi.spyOn(api, 'autofixLine')
  await renderGrid([line(0, { qc_status: 'error', qc_issues: [{ rule: 'TAG_PRESERVATION', message: 'Re-import needed: source is unparseable', severity: 'error' }] })])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}r{/Alt}{Alt>}q{/Alt}')
  expect(retranslate).not.toHaveBeenCalled()
  expect(autofix).not.toHaveBeenCalled()
})

test('malformed translation does not block row shortcuts', async () => {
  const current = line(0, { qc_status: 'error', qc_issues: [{ rule: 'TAG_PRESERVATION', message: 'Translation has malformed tags', severity: 'error' }] })
  const retranslate = vi.spyOn(api, 'retranslateLine').mockResolvedValue(current)
  const autofix = vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: current, outcome: 'kept', note: null })
  await renderGrid([current])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}r{/Alt}{Alt>}q{/Alt}')
  await waitFor(() => expect(retranslate).toHaveBeenCalledOnce())
  await waitFor(() => expect(autofix).toHaveBeenCalledOnce())
})

test('active row is marked and source placeholders remain chips', async () => {
  const { container } = await renderGrid([line(0), line(1, { source: '原文[[T1]]' })], { activeId: 1 })
  const active = container.querySelectorAll('[aria-current="true"]')
  expect(active).toHaveLength(1)
  expect(active[0]).toHaveAttribute('data-index', '1')
  expect(active[0]).toHaveClass('bg-indigo-tint', 'border-l-indigo-solid')
  expect(screen.getByText('[[T1]]')).toHaveClass('font-mono')
})

test('retranslate updates the row and reports the change', async () => {
  const updated = line(0, { translation: 'Retranslated' })
  vi.spyOn(api, 'retranslateLine').mockResolvedValue(updated)
  const onLineChange = vi.fn()
  await renderGrid([line(0)], { onLineChange })
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}r{/Alt}')
  expect(await screen.findByText('Retranslated')).toBeInTheDocument()
  expect(onLineChange).toHaveBeenCalledWith(updated)
})

test('status, QC, flag and note retain accessible marks', async () => {
  await renderGrid([line(0, { status: 'reviewed', qc_status: 'warning', qc_issues: [{ rule: 'R', message: 'Long row', severity: 'warning' }], flags: [{ note: 'Check tone' }], note: 'Kept honorific' })])
  expect(screen.getByRole('img', { name: 'Edited' })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'QC warning: Long row' })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Flagged: Check tone' })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Agent note: Kept honorific' })).toBeInTheDocument()
})

test('re-import reason also blocks row shortcuts', async () => {
  const retranslate = vi.spyOn(api, 'retranslateLine')
  const autofix = vi.spyOn(api, 'autofixLine')
  await renderGrid([warn(0, { reasons: ['Re-import needed'] })])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}r{/Alt}{Alt>}q{/Alt}')
  expect(retranslate).not.toHaveBeenCalled()
  expect(autofix).not.toHaveBeenCalled()
})

test('rows expose an open action and Space opens the line', async () => {
  const onOpen = vi.fn(); const current = line(0)
  await renderGrid([current], { onOpen })
  const row = screen.getByRole('button', { name: /open line 0/i })
  row.focus()
  await userEvent.keyboard(' ')
  expect(onOpen).toHaveBeenCalledWith(current, false)
})

test('an empty unsaved draft does not show the untranslated placeholder', async () => {
  await renderGrid([line(0, { translation: 'Existing' })], { drafts: { 0: '' } })
  expect(screen.getByText('Unsaved edit')).toBeInTheDocument()
  expect(screen.queryByText('Not translated yet')).not.toBeInTheDocument()
})

test('Alt+Down waits for the next page before focusing its row', async () => {
  let resolvePage!: (result: { total: number; items: LineOut[] }) => void
  const later = new Promise<{ total: number; items: LineOut[] }>((resolve) => { resolvePage = resolve })
  vi.spyOn(api, 'getLines').mockImplementation((_slug, params) => params?.offset ? later : Promise.resolve({ total: 201, items: Array.from({ length: 200 }, (_, i) => line(i)) }))
  mockViewport(1000, 128, 64)
  vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(12864)
  Object.defineProperty(HTMLElement.prototype, 'scrollTo', { configurable: true, value: function (this: HTMLElement, options: ScrollToOptions) {
    if (typeof options === 'object') this.scrollTop = options.top ?? 0
    setTimeout(() => fireEvent.scroll(this), 0)
  } })
  render(<MemoryRouter><Routes><Route element={<Outlet context={{ refresh: () => {} }} />}><Route index element={<div style={{ height: 128 }}><LineGrid slug="s" filters={{}} searching={null} drafts={{}} onOpen={() => {}} onVisibleChange={() => {}} scrollTarget={{ index: 199 }} initialRect={{ width: 1000, height: 128 }} /></div>} /></Route></Routes></MemoryRouter>)
  const row = await screen.findByText('原文199')
  row.closest<HTMLElement>('[data-index]')!.querySelector('button')!.focus()
  await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 50)) })
  await act(async () => resolvePage({ total: 201, items: [line(200)] }))
  await waitFor(() => expect(screen.getByText('原文200').closest('[data-index]')!.querySelector('button')).toHaveFocus())
})

test('the open button is separate from readable speakers and labeled marks', async () => {
  const { container } = await renderGrid([line(0, { speaker_raw: '愛佳', speaker_en: 'Aika', qc_status: 'warning', qc_issues: [{ rule: 'R', message: 'Long row', severity: 'warning' }], flags: [{ note: 'Check tone' }], note: 'Kept honorific' })])
  const button = screen.getByRole('button', { name: /open line 0/i })
  expect(button.tagName).toBe('BUTTON')
  expect(button).not.toContainElement(screen.getByText('愛佳'))
  expect(button).not.toContainElement(screen.getByText('Aika'))
  expect(button).not.toContainElement(screen.getByRole('img', { name: 'QC warning: Long row' }))
  expect(container.querySelector('[data-index]')).toContainElement(screen.getByRole('img', { name: 'Flagged: Check tone' }))
  expect(container.querySelector('[data-index]')).toContainElement(screen.getByRole('img', { name: 'Agent note: Kept honorific' }))
})

test('a cancelled queued row focus cannot steal focus', async () => {
  await renderGrid([line(0), line(1)])
  const [first, second] = boxes()
  first.focus()
  let queued!: FrameRequestCallback
  vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => { queued = cb; return 1 })
  const original = Element.prototype.querySelector
  let hideTarget = true
  const query = vi.spyOn(Element.prototype, 'querySelector').mockImplementation(function (this: Element, selector: string) {
    if (hideTarget && selector.includes('[data-index="1"]')) return null
    return original.call(this, selector)
  })
  fireEvent.keyDown(first, { altKey: true, code: 'ArrowDown', key: 'ArrowDown' })
  expect(queued).toBeDefined()
  fireEvent.wheel(first)
  hideTarget = false
  act(() => queued(0))
  expect(first).toHaveFocus()
  expect(second).not.toHaveFocus()
  query.mockRestore()
})

test('an older queued focus cannot replace a newer request for the same row', async () => {
  await renderGrid([line(0), line(1)])
  const [first, second] = boxes()
  first.focus()
  const queued: FrameRequestCallback[] = []
  vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => { queued.push(cb); return queued.length })
  const original = Element.prototype.querySelector
  let hideTarget = true
  const query = vi.spyOn(Element.prototype, 'querySelector').mockImplementation(function (this: Element, selector: string) {
    if (hideTarget && selector.includes('[data-index="1"]')) return null
    return original.call(this, selector)
  })
  fireEvent.keyDown(first, { altKey: true, code: 'ArrowDown', key: 'ArrowDown' })
  const older = queued.at(-1)!
  fireEvent.keyDown(first, { altKey: true, code: 'ArrowDown', key: 'ArrowDown' })
  const newer = queued.at(-1)!
  expect(newer).not.toBe(older)
  hideTarget = false
  act(() => older(0))
  expect(first).toHaveFocus()
  act(() => newer(0))
  expect(second).toHaveFocus()
  query.mockRestore()
})

beforeEach(mountToaster)
