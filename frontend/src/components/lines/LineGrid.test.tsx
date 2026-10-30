import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createRef } from 'react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { line } from '../../test/factories'
import { mockViewport } from '../../test/viewport'
import type { AutofixResult, LineOut } from '../../types'
import { LineGrid, type LineGridHandle } from './LineGrid'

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
                <LineGrid slug="s" filters={FILTERS} initialRect={{ width: 1000, height: 800 }} {...gridProps} />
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

const boxes = () => screen.queryAllByRole('textbox')

test('Ctrl+Enter saves, approves and moves focus', async () => {
  const edit = vi.spyOn(api, 'editLine').mockImplementation(async (_s, id, t) => ({ ...line(id), translation: t, status: 'reviewed' }))
  const approve = vi.spyOn(api, 'approveLine').mockImplementation(async (_s, id) => ({ ...line(id), status: 'approved' }))
  const refresh = vi.fn()
  await renderGrid([line(0), line(1)], refresh)
  const [first, second] = boxes()
  await userEvent.type(first, 'Hello')
  await userEvent.keyboard('{Control>}{Enter}{/Control}')
  expect(edit).toHaveBeenCalledTimes(1)
  expect(edit).toHaveBeenCalledWith('s', 0, 'Hello')
  expect(approve).toHaveBeenCalledWith('s', 0)
  expect(second).toHaveFocus()
  expect(edit).toHaveBeenCalledTimes(1) // the blur that followed did not save again
  expect(refresh).toHaveBeenCalled()
})

test('leaving a changed box saves it, leaving an unchanged one does not', async () => {
  const edit = vi.spyOn(api, 'editLine').mockImplementation(async (_s, id, t) => ({ ...line(id), translation: t }))
  await renderGrid([line(0, { translation: 'Same' }), line(1)])
  const [first, second] = boxes()
  await userEvent.click(first)
  await userEvent.click(second)
  expect(edit).not.toHaveBeenCalled()
  await userEvent.type(second, 'New')
  await userEvent.click(first)
  expect(edit).toHaveBeenCalledWith('s', 1, 'New')
})

test('Alt+R retranslates current row', async () => {
  vi.spyOn(api, 'retranslateLine').mockResolvedValue({ ...line(0), translation: 'EN0', status: 'drafted' })
  await renderGrid([line(0)])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}r{/Alt}')
  expect(await screen.findByDisplayValue('EN0')).toBeInTheDocument()
})

test('Alt+ArrowDown and Alt+ArrowUp move focus between rows', async () => {
  await renderGrid([line(0), line(1)])
  const [first, second] = boxes()
  first.focus()
  await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
  expect(second).toHaveFocus()
  await userEvent.keyboard('{Alt>}{ArrowUp}{/Alt}')
  expect(first).toHaveFocus()
})

test('Approve is offered only for a translated line, and approves it', async () => {
  const approve = vi.spyOn(api, 'approveLine').mockImplementation(async (_s, id) => ({ ...line(id), translation: 'Hi', status: 'approved' }))
  await renderGrid([line(0), line(1, { translation: 'Hi' })])
  expect(screen.getAllByRole('button', { name: 'Approve' })).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
  expect(approve).toHaveBeenCalledWith('s', 1)
  expect(await screen.findByText('Approved')).toBeInTheDocument()
})

const qcError = { qc_status: 'error' as const, qc_issues: [{ rule: 'TAG_PRESERVATION', message: 'Missing tag [l]', severity: 'error' as const }] }

test('a line with QC errors offers no Approve: it would ship as the original Japanese', async () => {
  await renderGrid([line(0, { translation: 'Hi', ...qcError })])
  expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
})

test('Ctrl+Enter saves but does not approve a line that still has QC errors', async () => {
  const edit = vi.spyOn(api, 'editLine').mockImplementation(async (_s, id, t) => ({ ...line(id), translation: t, status: 'reviewed', ...qcError }))
  const approve = vi.spyOn(api, 'approveLine')
  await renderGrid([line(0), line(1)])
  const [first] = boxes()
  await userEvent.type(first, 'Hello')
  await userEvent.keyboard('{Control>}{Enter}{/Control}')
  expect(edit).toHaveBeenCalledWith('s', 0, 'Hello')
  expect(approve).not.toHaveBeenCalled()
  expect(await screen.findByRole('alert')).toHaveTextContent('Line 0 has QC errors, so it was not approved: Missing tag [l]')
  expect(first).toHaveFocus()
})

test('an orphaned line can only have its translation discarded', async () => {
  const edit = vi.spyOn(api, 'editLine').mockImplementation(async (_s, id) => ({ ...line(id), status: 'orphaned', translation: null }))
  await renderGrid([line(0, { status: 'orphaned', translation: 'Old [[T1]]' })])
  expect(boxes()).toHaveLength(0)
  expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Discard translation' }))
  expect(edit).toHaveBeenCalledWith('s', 0, '')
  expect(screen.queryByRole('button', { name: 'Discard translation' })).not.toBeInTheDocument()
})

test('masked source renders as chips while the edit box stays plain', async () => {
  await renderGrid([line(0, { source: 'こんにちは[[T1]]', translation: 'Hi [[T1]]' })])
  expect(screen.getByText('[[T1]]')).toHaveClass('font-mono')
  expect(boxes()[0]).toHaveValue('Hi [[T1]]')
})

test('a failed save shows the backend detail', async () => {
  vi.spyOn(api, 'editLine').mockRejectedValue(new api.ApiError(409, { detail: 're-import needed' }))
  await renderGrid([line(0)])
  await userEvent.type(boxes()[0], 'x')
  await userEvent.tab()
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not save the translation. re-import needed')
})

test('a re-translate the server refuses shows its reason', async () => {
  vi.spyOn(api, 'retranslateLine').mockRejectedValue(new api.ApiError(409, { detail: 'no draft runner' }))
  await renderGrid([line(0)])
  boxes()[0].focus()
  await userEvent.keyboard('{Alt>}r{/Alt}')
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Could not re-translate the line.')
  expect(alert).toHaveTextContent('no draft runner')
})

test('text typed into a row that is then unmounted is saved once', async () => {
  const edit = vi.spyOn(api, 'editLine').mockImplementation(async (_s, id, t) => ({ ...line(id), translation: t }))
  const { unmount } = await renderGrid([line(0), line(1)])
  await userEvent.type(boxes()[1], 'Typed')
  unmount() // a row scrolled out of the window goes the same way, with no blur
  await waitFor(() => expect(edit).toHaveBeenCalledTimes(1))
  expect(edit).toHaveBeenCalledWith('s', 1, 'Typed')
})

test('an untouched row that unmounts saves nothing', async () => {
  const edit = vi.spyOn(api, 'editLine')
  const { unmount } = await renderGrid([line(0, { translation: 'Same' })])
  unmount()
  expect(edit).not.toHaveBeenCalled()
})

test('focusing a row or moving with Alt+ArrowDown calls onActivate', async () => {
  const onActivate = vi.fn()
  const l0 = line(0)
  const l1 = line(1)
  await renderGrid([l0, l1], { onActivate })
  const [first, second] = boxes()
  first.focus()
  expect(onActivate).toHaveBeenCalledWith(l0)
  await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
  expect(second).toHaveFocus()
  expect(onActivate).toHaveBeenCalledWith(l1)
})

test('clicking an orphaned row calls onActivate with that line', async () => {
  const onActivate = vi.fn()
  const orphaned = line(0, { status: 'orphaned' })
  await renderGrid([orphaned], { onActivate })
  await userEvent.click(screen.getByText('原文0'))
  expect(onActivate).toHaveBeenCalledWith(orphaned)
})

test('activeId marks only that row with aria-current="true"', async () => {
  const l0 = line(0)
  const l1 = line(1)
  const { container } = await renderGrid([l0, l1], { activeId: 1 })
  const activeRows = container.querySelectorAll('[aria-current="true"]')
  expect(activeRows).toHaveLength(1)
  expect(activeRows[0]).toHaveAttribute('data-index', '1')
  expect(activeRows[0].className).toContain('bg-indigo-tint')
  expect(activeRows[0].className).toContain('border-l-indigo-solid')
})

test("the active row's English box has the indigo-line border", async () => {
  const l0 = line(0)
  const l1 = line(1)
  await renderGrid([l0, l1], { activeId: 1 })
  expect(boxes()[1]).toHaveClass('border-indigo-line')
  expect(boxes()[0]).toHaveClass('border-rule')
})

test('save and Alt+R call onLineChange with the updated line', async () => {
  const savedLine = { ...line(0), translation: 'Edited' }
  const retranslatedLine = { ...line(0), translation: 'Retranslated', status: 'drafted' as const }
  vi.spyOn(api, 'editLine').mockResolvedValue(savedLine)
  vi.spyOn(api, 'retranslateLine').mockResolvedValue(retranslatedLine)
  const onLineChange = vi.fn()

  await renderGrid([line(0)], { onLineChange })
  const [first] = boxes()
  await userEvent.type(first, 'x')
  await userEvent.tab()
  expect(onLineChange).toHaveBeenCalledWith(savedLine)

  onLineChange.mockClear()
  first.focus()
  await userEvent.keyboard('{Alt>}r{/Alt}')
  await screen.findByDisplayValue('Retranslated')
  expect(onLineChange).toHaveBeenCalledWith(retranslatedLine)
})

test('compact mode hides the Line column header and row ordinal and file path cells', async () => {
  const l0 = line(0, { file_path: 'scenario/first.ks' })
  const { unmount } = await renderGrid([l0], { compact: false })
  expect(screen.getByText('Line')).toBeInTheDocument()
  expect(screen.getByText('scenario/first.ks')).toBeInTheDocument()
  unmount()

  // When compact is true, they are hidden
  await renderGrid([l0], { compact: true })
  expect(screen.queryByText('Line')).not.toBeInTheDocument()
  expect(screen.queryByText('scenario/first.ks')).not.toBeInTheDocument()
  expect(screen.getByText('Speaker')).toBeInTheDocument()
  expect(screen.getByText('Japanese')).toBeInTheDocument()
  expect(screen.getByText('English')).toBeInTheDocument()
  expect(screen.getByText('State')).toBeInTheDocument()
})

test('each status shows its pill, icon and tone', async () => {
  const cases = [
    { status: 'untranslated' as const, label: 'Untranslated', iconClass: 'lucide-circle', toneClass: 'bg-paper' },
    { status: 'drafted' as const, label: 'Drafted', iconClass: 'lucide-triangle', toneClass: 'bg-indigo-tint' },
    { status: 'accepted' as const, label: 'Accepted', iconClass: 'lucide-square', toneClass: 'bg-indigo-tint' },
    { status: 'reviewed' as const, label: 'Edited', iconClass: 'lucide-diamond', toneClass: 'bg-indigo-tint' },
    { status: 'approved' as const, label: 'Approved', iconClass: 'lucide-circle-check', toneClass: 'bg-moss-tint' },
    { status: 'orphaned' as const, label: 'Orphaned', iconClass: 'lucide-hexagon', toneClass: 'bg-paper' },
  ]
  const lines = cases.map((c, i) =>
    line(i, {
      status: c.status,
      translation: c.status === 'orphaned' ? null : 'x',
    }),
  )
  await renderGrid(lines, { compact: true })
  for (const c of cases) {
    const pill = screen.getByText(c.label).closest('.rounded-full')
    expect(pill).not.toBeNull()
    expect(pill).toHaveClass(c.toneClass)
    const svg = pill?.querySelector('svg')
    expect(svg).toHaveClass(c.iconClass)
  }
})

test('the grid pill for a reviewed line reads "Edited" and no "Reviewed" text is rendered', async () => {
  await renderGrid([line(0, { status: 'reviewed', translation: 'Hello' })])
  expect(screen.getByText('Edited')).toBeInTheDocument()
  expect(screen.queryByText('Reviewed')).not.toBeInTheDocument()
})

test('Approve shows only on a row that can be approved', async () => {
  const lines = [
    line(0),
    line(1, { translation: 'Hi', status: 'approved' }),
    line(2, { translation: 'Hi', status: 'orphaned' }),
    line(3, { translation: 'Hi', ...qcError }),
    line(4, { translation: 'Hi', status: 'accepted' }),
  ]
  await renderGrid(lines)
  const approveButtons = screen.getAllByRole('button', { name: 'Approve' })
  expect(approveButtons).toHaveLength(1)
  expect(approveButtons[0].closest('[data-index]')).toHaveAttribute('data-index', '4')
})

test('a row with QC warning, flag and note keeps three marks, the pill and Approve', async () => {
  await renderGrid([
    line(0, {
      translation: 'Hi',
      qc_status: 'warning',
      qc_issues: [{ rule: 'R', message: 'Long row', severity: 'warning' }],
      flags: [{ note: 'Check tone' }],
      note: 'Kept honorific',
    }),
  ])
  expect(screen.getByRole('img', { name: 'QC warning: Long row' })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Flagged: Check tone' })).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Agent note: Kept honorific' })).toBeInTheDocument()
  expect(screen.getByText('Drafted').closest('.rounded-full')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument()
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
  expect(await screen.findByDisplayValue('Fixed EN0')).toBeInTheDocument()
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
  expect(await screen.findByDisplayValue('EN0')).toBeInTheDocument()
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
  expect(boxes()).toHaveLength(0)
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
  expect(await screen.findByDisplayValue('Fixed EN0')).toBeInTheDocument()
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

test.each([false, true])('rows stack at the grid container threshold (compact=%s)', async (compact) => {
  const { container } = await renderGrid([line(0, { translation: 'Hi', speaker_raw: 'Alice' })], { compact })
  const row = container.querySelector('[data-index="0"]') as HTMLElement
  const threshold = compact ? '790' : '920'
  expect(container.innerHTML).not.toContain(`min-w-[${threshold}px]`)
  expect(row.className).toContain(`@max-[${threshold}px]:grid-cols-1`)
  expect(screen.getByText('Speaker').parentElement?.className).toContain(`@max-[${threshold}px]:hidden`)
  expect(screen.getByText('Alice').parentElement).toContainElement(screen.getByText('Drafted'))
  expect(screen.getByRole('textbox').parentElement).toContainElement(screen.getByRole('button', { name: 'Approve' }))
})

test.each([false, true])('column form puts Approve in its own row under the state cell (compact=%s)', async (compact) => {
  const { container } = await renderGrid([line(0, { translation: 'Hi', qc_status: 'warning', flags: [{ note: 'x' }], note: 'n' })], { compact })
  const state = screen.getByText('Drafted').closest('.rounded-full')!.parentElement!
  const approve = screen.getByRole('button', { name: 'Approve' })
  const column = compact ? 'col-start-4' : 'col-start-5'
  expect(state).toHaveClass(column, 'row-start-1')
  expect(approve).toHaveClass(column, 'row-start-2')
  expect(approve.className).not.toContain('mt-7')
  // the Japanese and English cells span both rows, so a wrapped state cell grows row 1 instead of meeting Approve
  expect(container.querySelector('[lang="ja"]')).toHaveClass('row-span-2')
  expect(screen.getByRole('textbox')).toHaveClass('row-span-2')
})

test.each([64, 140])('Alt+Down focuses the next row with measured height %i', async (height) => {
  await renderGrid([line(0), line(1)], {}, {}, height)
  const [first, second] = boxes()
  first.focus()
  await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
  expect(second).toHaveFocus()
})
