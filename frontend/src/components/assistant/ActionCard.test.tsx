import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { AssistantCard, AssistantMessage } from '../../types'
import { ActionCard } from './ActionCard'

const card = (over: Partial<AssistantCard> = {}): AssistantCard => ({
  tool_call_id: 'c1', tool: 'start_run', args: {}, summary: 'Run the pipeline on 3 files.', reason: 'You asked for a draft.',
  ask: 'mode', notice: null, diff: null, snapshot: {}, state: 'pending', outcome: null, ...over,
})
const row = (over: Partial<AssistantCard> = {}, label: string | null = 'Start a run'): AssistantMessage => ({
  id: 1, role: 'card', kind: 'text', text: null, tool_calls: null, card: card(over), context: null, summary: null, ok: null,
  tool: null, label, tokens_in: null, tokens_out: null, cost: null, model: null, created_at: '2026-10-29T00:00:00',
})
const show = (r: AssistantMessage, disabled = false, onAnswer = vi.fn()) => {
  render(
    <MemoryRouter>
      <ActionCard slug="dc5" row={r} disabled={disabled} onAnswer={onAnswer} />
    </MemoryRouter>,
  )
  return onAnswer
}

test('pending run card shows summary, reason and Run and Cancel', () => {
  show(row())
  expect(screen.getByText('Start a run')).toBeTruthy()
  expect(screen.getByText('Run the pipeline on 3 files.')).toBeTruthy()
  const why = screen.getByText('Why: You asked for a draft.')
  expect(why.className).toContain('bg-why')
  expect(why.className).not.toContain('text-why')
  expect(screen.getByRole('button', { name: 'Allow' })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Cancel' })).toBeTruthy()
})

test('edit card says Save edit and shows the Japanese and the word diff', () => {
  show(row({ tool: 'edit_line', diff: { japanese: '今日は晴れ', current: 'It is rainy today.', proposed: 'It is sunny today.' } }, 'Edit line'))
  expect(screen.getByRole('button', { name: 'Save edit' })).toBeTruthy()
  expect(screen.getByText('今日は晴れ')).toBeTruthy()
  const diff = screen.getByRole('group', { name: 'Changes' })
  expect(diff.querySelector('[data-kind="del"]')).toBeTruthy()
  expect(diff.querySelector('[data-kind="add"]')).toBeTruthy()
  expect(diff.textContent).toContain('sunny')
})

test('an edit card with no current text shows the proposal as added', () => {
  show(row({ tool: 'edit_line', diff: { japanese: 'はい', current: null, proposed: 'Yes.' } }, 'Edit line'))
  const diff = screen.getByRole('group', { name: 'Changes' })
  expect(diff.querySelector('[data-kind="add"]')?.textContent).toContain('Yes.')
  expect(diff.querySelector('[data-kind="del"]')).toBeNull()
})

test('approve card says Approve', () => {
  show(row({ tool: 'approve_line' }, 'Approve line'))
  expect(screen.getByRole('button', { name: 'Approve' })).toBeTruthy()
})

test('every notice line is shown', () => {
  show(row({ notice: 'Line edits always ask, even in Yolo\nThis replaces a line you reviewed' }))
  expect(screen.getByText('Line edits always ask, even in Yolo').closest('div')?.className).toContain('bg-ochre-tint')
  expect(screen.getByText('This replaces a line you reviewed')).toBeTruthy()
})

test('Run and Cancel call onAnswer', async () => {
  const onAnswer = show(row())
  await userEvent.click(screen.getByRole('button', { name: 'Allow' }))
  expect(onAnswer).toHaveBeenLastCalledWith('run')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(onAnswer).toHaveBeenLastCalledWith('cancel')
})

test('disabled pending card cannot be clicked', async () => {
  const onAnswer = show(row(), true)
  const run = screen.getByRole('button', { name: 'Allow' }) as HTMLButtonElement
  const cancel = screen.getByRole('button', { name: 'Cancel' }) as HTMLButtonElement
  expect(run.disabled).toBe(true)
  expect(cancel.disabled).toBe(true)
  await userEvent.click(run)
  expect(onAnswer).not.toHaveBeenCalled()
})

test('running card has no buttons and says Running', () => {
  show(row({ state: 'running' }))
  expect(screen.getByText('Running')).toBeTruthy()
  expect(screen.queryByRole('button')).toBeNull()
})

test('ran, failed, cancelled and declined show their outcome text', () => {
  const { unmount } = render(<MemoryRouter><ActionCard slug="dc5" row={row({ state: 'ran', outcome: 'Started job 7' })} disabled={false} onAnswer={vi.fn()} /></MemoryRouter>)
  expect(screen.getByText('Done: Started job 7').className).toContain('text-moss-ink')
  expect(screen.queryByRole('button')).toBeNull()
  unmount()
  const failed = render(<MemoryRouter><ActionCard slug="dc5" row={row({ state: 'failed', outcome: 'No runner' })} disabled={false} onAnswer={vi.fn()} /></MemoryRouter>)
  expect(screen.getByText('Failed: No runner').className).toContain('text-crimson')
  failed.unmount()
  const cancelled = render(<MemoryRouter><ActionCard slug="dc5" row={row({ state: 'cancelled' })} disabled={false} onAnswer={vi.fn()} /></MemoryRouter>)
  expect(screen.getByText('Cancelled').className).toContain('text-muted')
  cancelled.unmount()
  render(<MemoryRouter><ActionCard slug="dc5" row={row({ state: 'declined' })} disabled={false} onAnswer={vi.fn()} /></MemoryRouter>)
  expect(screen.getByText('Not run: you sent a new message')).toBeTruthy()
})

test('a #id in the summary is a line link', () => {
  show(row({ summary: 'Approve #1478 as it stands.' }))
  expect(screen.getByRole('link', { name: 'Open line #1478' }).getAttribute('href')).toBe('/p/dc5/lines?line=1478')
})

test('a blank reason draws no Why line', () => {
  show(row({ reason: '  ' }))
  expect(screen.queryByText(/Why:/)).toBeNull()
})
