import { beforeEach } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter } from 'react-router'
import * as api from '../../services/api'
import { historyEntry, line } from '../../test/factories'
import type { LineOut } from '../../types'
import { LineCard, type LineCardProps } from './LineCard'
import { findToast, mountToaster, toastTone } from '../../test/toast'

const preview = (lines: string[], fits = true) => ({
  lines, fits, chars_per_line: 46, lines_per_box: 3, longest_row: Math.max(0, ...lines.map((row) => row.length)),
})
const saved = (overrides: Partial<LineOut> = {}) =>
  line(9355, { translation: 'Hello.', status: 'accepted', preview: preview(['Hello.']), ...overrides })

beforeEach(() => {
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
})
afterEach(() => vi.useRealTimers())

/** The card with its draft held the way the page holds it. */
function Harness({ initialDraft = null, ...props }: Partial<LineCardProps> & { initialDraft?: string | null }) {
  const [draft, setDraft] = useState<string | null>(initialDraft)
  const onDraft = (text: string | null) => { setDraft(text); props.onDraft?.(text) }
  return (
    <MemoryRouter>
      <LineCard
        slug="s"
        line={saved()}
        searching={false}
        onClose={() => {}}
        onSaved={() => {}}
        onApproveNext={() => {}}
        onAutofix={() => {}}
        autofixPending={false}
        onOpenInScene={() => {}}
        focusEditor={false}
        {...props}
        draft={draft}
        onDraft={onDraft}
      />
    </MemoryRouter>
  )
}

const box = () => screen.getByRole('textbox', { name: 'English' })
const button = (name: string | RegExp) => screen.getByRole('button', { name })

test('approved and unchanged: Approved disabled, Save disabled, Re-translate enabled', () => {
  render(<Harness line={saved({ status: 'approved' })} />)
  expect(button('Approved')).toBeDisabled()
  expect(button('Save')).toBeDisabled()
  expect(button('Re-translate')).toBeEnabled()
})

test('editing enables Save and Approve, disables Re-translate and Auto-fix, shows Discard edit', () => {
  const warning = { rule: 'BOX_OVERFLOW', message: 'Wraps to 4 lines', severity: 'warning' as const }
  render(<Harness line={saved({ status: 'approved', qc_status: 'warning', qc_issues: [warning] })} />)
  fireEvent.change(box(), { target: { value: 'Hello there.' } })
  expect(button('Save')).toBeEnabled()
  expect(button('Approve')).toBeEnabled()
  expect(button('Re-translate')).toBeDisabled()
  expect(button('Re-translate')).toHaveAttribute('title', 'Save or discard your edit first: this replaces the text')
  expect(button('Auto-fix')).toBeDisabled()
  expect(screen.getByText(/Unsaved edit, kept if you open another line/)).toBeInTheDocument()
  expect(button('Discard edit')).toBeInTheDocument()
})

test('Discard edit restores the saved text', () => {
  const onDraft = vi.fn()
  render(<Harness initialDraft="Changed." onDraft={onDraft} />)
  expect(box()).toHaveValue('Changed.')
  fireEvent.click(button('Discard edit'))
  expect(onDraft).toHaveBeenLastCalledWith(null)
  expect(box()).toHaveValue('Hello.')
  expect(screen.queryByText(/Unsaved edit/)).not.toBeInTheDocument()
})

test('untranslated and empty: Approve and Save disabled, button reads Translate', () => {
  render(<Harness line={line(5, { status: 'untranslated' })} />)
  expect(button('Approve')).toBeDisabled()
  expect(button('Save')).toBeDisabled()
  expect(button('Translate')).toBeEnabled()
  expect(screen.getByText('Shows the line as the game will draw it once there is English.')).toBeInTheDocument()
})

test('an orphan is read-only with no actions', () => {
  const warning = { rule: 'BOX_OVERFLOW', message: 'Wraps to 4 lines', severity: 'warning' as const }
  render(<Harness line={saved({ status: 'orphaned', qc_status: 'warning', qc_issues: [warning] })} />)
  expect(box()).toHaveAttribute('readonly')
  for (const name of ['Approve', 'Save', 'Re-translate', 'Auto-fix']) {
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  }
  expect(screen.getByText('Wraps to 4 lines')).toBeInTheDocument()
})

test('a line that needs a re-import is read-only with no actions', () => {
  render(<Harness line={saved({ reasons: ['Re-import needed'] })} />)
  expect(box()).toHaveAttribute('readonly')
  expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
})

test('Ctrl+Enter saves the edit, approves and asks for the next line', async () => {
  const edit = vi.spyOn(api, 'editLine').mockResolvedValue(saved({ translation: 'Hi.' }))
  const approved = saved({ translation: 'Hi.', status: 'approved' })
  const approve = vi.spyOn(api, 'approveLine').mockResolvedValue(approved)
  const onApproveNext = vi.fn()
  const onSaved = vi.fn()
  render(<Harness onApproveNext={onApproveNext} onSaved={onSaved} />)
  fireEvent.change(box(), { target: { value: 'Hi.' } })
  fireEvent.keyDown(box(), { key: 'Enter', ctrlKey: true })
  await waitFor(() => expect(onApproveNext).toHaveBeenCalledWith(approved))
  expect(edit).toHaveBeenCalledWith('s', 9355, 'Hi.')
  expect(approve).toHaveBeenCalledWith('s', 9355)
  expect(edit.mock.invocationCallOrder[0]).toBeLessThan(approve.mock.invocationCallOrder[0])
  expect(onSaved).toHaveBeenCalledWith(approved)
  expect(await findToast()).toHaveTextContent('Line approved.')
  expect(toastTone()).toBe('success')
})

test('a failed save keeps the edit and says why', async () => {
  vi.spyOn(api, 'editLine').mockRejectedValue(new api.ApiError(409, { detail: 'a person approved it' }))
  render(<Harness initialDraft="Changed." />)
  fireEvent.click(button('Save'))
  expect(await findToast()).toHaveTextContent('Could not save the line. a person approved it')
  expect(box()).toHaveValue('Changed.')
})

test('Esc closes and keeps the draft', () => {
  const onClose = vi.fn()
  const onDraft = vi.fn()
  render(<Harness onClose={onClose} onDraft={onDraft} />)
  fireEvent.change(box(), { target: { value: 'Draft.' } })
  fireEvent.keyDown(box(), { key: 'Escape' })
  expect(onClose).toHaveBeenCalledTimes(1)
  expect(onDraft).not.toHaveBeenCalledWith(null)
})

test('the game window shows the English speaker name', () => {
  render(<Harness line={saved({ speaker_raw: '愛佳', speaker_en: 'Aika' })} />)
  expect(screen.getAllByText('Aika').length).toBeGreaterThan(0)
  expect(screen.getByText('Name box: Aika')).toBeInTheDocument()
  expect(screen.getByText('Fits the game window: 1 of 3 rows')).toBeInTheDocument()
})

test('typing asks for a preview and shows its overflow', async () => {
  vi.useFakeTimers()
  const ask = vi.spyOn(api, 'previewLine').mockResolvedValue(preview(['a', 'b', 'c', 'd'], false))
  render(<Harness />)
  fireEvent.change(box(), { target: { value: 'Long' } })
  fireEvent.change(box(), { target: { value: 'Longer text' } })
  expect(ask).not.toHaveBeenCalled()
  await act(async () => { await vi.advanceTimersByTimeAsync(250) })
  expect(ask).toHaveBeenCalledTimes(1)
  expect(ask).toHaveBeenCalledWith('s', 9355, 'Longer text')
  expect(screen.getByText('Too long for the game window: 4 rows, it holds 3')).toBeInTheDocument()
})

test('a word wider than the box says so', () => {
  const tooWide = { lines: ['x'.repeat(70)], fits: false, chars_per_line: 59, lines_per_box: 5, longest_row: 70 }
  render(<Harness line={saved({ preview: tooWide })} />)
  expect(screen.getByText('Too long for the game window: a word is 70 wide, a row holds 59')).toBeInTheDocument()
})

test('a speaker without English shows the Characters hint', () => {
  render(<Harness line={saved({ speaker_raw: '謎の声', speaker_en: null })} />)
  expect(screen.getByText('No English name')).toBeInTheDocument()
  expect(screen.getByText(/The game will show 謎の声 in the name box/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Name this speaker in Characters' })).toHaveAttribute('href', '/p/s/reference?tab=characters&item=t%E8%AC%8E%E3%81%AE%E5%A3%B0')
})

test('the Characters link carries the trimmed speaker tag', () => {
  render(<Harness line={saved({ speaker_raw: '店長 ', speaker_en: null })} />)
  expect(screen.getByRole('link', { name: 'Name this speaker in Characters' })).toHaveAttribute('href', '/p/s/reference?tab=characters&item=t%E5%BA%97%E9%95%B7')
})

test('a whitespace-only speaker tag gets no Characters link', () => {
  render(<Harness line={saved({ speaker_raw: '　 ', speaker_en: null })} />)
  expect(screen.queryByRole('link', { name: 'Name this speaker in Characters' })).not.toBeInTheDocument()
})

test('History opens by default after an agent change', () => {
  const { unmount } = render(<Harness line={saved({ last_stage: 'fluency' })} />)
  expect(screen.getByText('History').closest('details')).toHaveAttribute('open')
  unmount()
  render(<Harness line={saved({ last_stage: 'human' })} />)
  expect(screen.getByText('History').closest('details')).not.toHaveAttribute('open')
})

test('Open in scene shows only while searching', () => {
  const onOpenInScene = vi.fn()
  const { unmount } = render(<Harness />)
  expect(screen.queryByRole('button', { name: 'Open in scene' })).not.toBeInTheDocument()
  unmount()
  render(<Harness searching onOpenInScene={onOpenInScene} />)
  fireEvent.click(button('Open in scene'))
  expect(onOpenInScene).toHaveBeenCalled()
})

test('a failed approve after a saved edit keeps the saved text on the card', async () => {
  const edited = saved({ translation: 'Hi.', status: 'reviewed' })
  vi.spyOn(api, 'editLine').mockResolvedValue(edited)
  vi.spyOn(api, 'approveLine').mockRejectedValue(new api.ApiError(409, { detail: 'busy' }))
  const onSaved = vi.fn()
  render(<Harness onSaved={onSaved} initialDraft="Hi." />)
  fireEvent.click(button('Approve'))
  expect(await findToast()).toHaveTextContent('Could not approve the line. busy')
  expect(onSaved).toHaveBeenCalledWith(edited)
})

test('a repeated Ctrl+Enter approves once', async () => {
  let finish!: (line: LineOut) => void
  const approve = vi.spyOn(api, 'approveLine').mockReturnValue(new Promise((resolve) => { finish = resolve }))
  render(<Harness />)
  fireEvent.keyDown(box(), { key: 'Enter', ctrlKey: true })
  fireEvent.keyDown(box(), { key: 'Enter', ctrlKey: true, repeat: true })
  fireEvent.keyDown(box(), { key: 'Enter', ctrlKey: true })
  finish(saved({ status: 'approved' }))
  await waitFor(() => expect(approve).toHaveBeenCalledTimes(1))
})

test('Esc that ends an IME composition does not close the card', () => {
  const onClose = vi.fn()
  render(<Harness onClose={onClose} />)
  fireEvent.keyDown(box(), { key: 'Escape', isComposing: true })
  expect(onClose).not.toHaveBeenCalled()
})

test('a line with QC errors cannot be approved as it is', () => {
  const error = { rule: 'TAG_PRESERVATION', message: 'A tag went missing', severity: 'error' as const }
  render(<Harness line={saved({ qc_status: 'error', qc_issues: [error] })} />)
  expect(button('Approve')).toBeDisabled()
  expect(button('Approve')).toHaveAttribute('title', 'Fix the QC errors first: an approved line with errors ships as the Japanese')
})

test('an edit that still has QC errors is saved but not approved', async () => {
  const error = { rule: 'TAG_PRESERVATION', message: 'A tag went missing', severity: 'error' as const }
  const edited = saved({ translation: 'Hi.', status: 'reviewed', qc_status: 'error', qc_issues: [error] })
  vi.spyOn(api, 'editLine').mockResolvedValue(edited)
  const approve = vi.spyOn(api, 'approveLine')
  const onSaved = vi.fn()
  const onApproveNext = vi.fn()
  render(<Harness onSaved={onSaved} onApproveNext={onApproveNext} initialDraft="Hi." />)
  fireEvent.keyDown(box(), { key: 'Enter', ctrlKey: true })
  expect(await findToast()).toHaveTextContent('Line 9355 still has QC errors, so it was not approved: A tag went missing')
  expect(toastTone()).toBe('warning')
  expect(onSaved).toHaveBeenCalledWith(edited)
  expect(approve).not.toHaveBeenCalled()
  expect(onApproveNext).not.toHaveBeenCalled()
})

test('an orphan with a parked translation can have it discarded', async () => {
  const cleared = saved({ status: 'orphaned', translation: null })
  const edit = vi.spyOn(api, 'editLine').mockResolvedValue(cleared)
  const onSaved = vi.fn()
  render(<Harness line={saved({ status: 'orphaned' })} onSaved={onSaved} />)
  fireEvent.click(button('Discard translation'))
  await waitFor(() => expect(onSaved).toHaveBeenCalledWith(cleared))
  expect(edit).toHaveBeenCalledWith('s', 9355, '')
})

test('the History count names entries, since a check that kept the text is no change', async () => {
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [historyEntry({ id: '1', action: 'kept', text: null }), historyEntry({ id: '2', text: 'Hello.' })] })
  render(<Harness />)
  expect(await screen.findByText('2 entries')).toBeInTheDocument()
})

test('opening another line keeps the history count on screen, dimmed, until its own arrives', async () => {
  let answer!: (value: { entries: ReturnType<typeof historyEntry>[] }) => void
  vi.spyOn(api, 'getLineHistory')
    .mockResolvedValueOnce({ entries: [historyEntry({ id: '1' }), historyEntry({ id: '2' })] })
    .mockReturnValueOnce(new Promise((resolve) => { answer = resolve }))
  const { rerender } = render(<Harness line={saved()} />)
  expect(await screen.findByText('2 entries')).toBeInTheDocument()
  rerender(<Harness line={saved({ id: 9356, ordinal: 2 })} />)
  expect(screen.getByText('2 entries')).toHaveClass('opacity-55')
  await act(async () => answer({ entries: [historyEntry({ id: '3' })] }))
  expect(await screen.findByText('1 entry')).not.toHaveClass('opacity-55')
})

beforeEach(mountToaster)
