import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { TryTable } from './TryTable'
import type { TryCell } from '../../types'

const cell: TryCell = { line_id: 1, column: 0, status: 'done', action: 'restore', text: 'new', note: 'why', detail: null, reason: null, tokens_in: 2, tokens_out: 3 }
const props = { rows: [{ id: 1, source: '日本語', translation: 'old' }], cells: [cell], columns: [{ system: '', user: '' }], labels: ['Saved template'], selected: null, onSelect: vi.fn() }

test('renders a restore diff and token totals and selects its row', async () => {
  render(<TryTable {...props} />)
  expect(screen.getByText('−')).toBeInTheDocument()
  expect(screen.getByText('+')).toBeInTheDocument()
  expect(screen.getByText(/2 tokens in/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('row', { name: /#1/ }))
  expect(props.onSelect).toHaveBeenCalledWith(1)
})

test('gives the line and answer columns equal widths and groups token thousands', () => {
  render(<TryTable {...props} cells={[{ ...cell, tokens_in: 156686, tokens_out: 17415 }]} />)
  expect(screen.getByRole('table')).toHaveClass('table-fixed')
  expect(screen.getByText('156,686 tokens in / 17,415 tokens out')).toBeInTheDocument()
})

test('folds an unusable raw reply', async () => {
  render(<TryTable {...props} cells={[{ ...cell, status: 'no_answer', detail: 'raw reply', text: null }]} />)
  expect(screen.getByText('No usable answer')).toBeInTheDocument()
  expect(screen.getByText('raw reply')).not.toBeVisible()
  await userEvent.click(screen.getByText('Show reply'))
  expect(screen.getByText('raw reply')).toBeInTheDocument()
})

test('shows pending, blocked, stopped and failure details', () => {
  const rows = [1, 2, 3, 4].map(id => ({ id, source: `source ${id}`, translation: null }))
  render(<TryTable {...props} rows={rows} cells={[
    { ...cell, line_id: 1, status: 'pending' },
    { ...cell, line_id: 2, status: 'failed', reason: 'blocked' },
    { ...cell, line_id: 3, status: 'cancelled' },
    { ...cell, line_id: 4, status: 'failed', detail: 'failure' },
  ]} />)
  expect(screen.getByText('Waiting')).toBeInTheDocument()
  expect(screen.getByText('Blocked by prompt filter')).toBeInTheDocument()
  expect(screen.getByText('Stopped')).toBeInTheDocument()
  expect(screen.getByText('failure')).toBeInTheDocument()
})

test.each([['Enter', '{Enter}'], ['Space', ' ']])('%s on a focused row selects it, other keys do not', async (_name, keys) => {
  const onSelect = vi.fn()
  render(<TryTable {...props} onSelect={onSelect} />)
  screen.getByRole('row', { name: /#1/ }).focus()
  await userEvent.keyboard('a')
  expect(onSelect).not.toHaveBeenCalled()
  await userEvent.keyboard(keys)
  expect(onSelect).toHaveBeenCalledExactlyOnceWith(1)
})

test('Enter and Space on the Show reply summary belong to the summary, not the row', () => {
  const onSelect = vi.fn()
  render(<TryTable {...props} onSelect={onSelect} cells={[{ ...cell, status: 'no_answer', detail: 'raw reply', text: null }]} />)
  const summary = screen.getByText('Show reply')
  expect(fireEvent.keyDown(summary, { key: 'Enter' })).toBe(true)
  expect(fireEvent.keyDown(summary, { key: ' ' })).toBe(true)
  expect(onSelect).not.toHaveBeenCalled()
})

test('header cells match the body padding and use the muted small style', () => {
  render(<TryTable {...props} />)
  for (const header of screen.getAllByRole('columnheader')) expect(header).toHaveClass('p-3', 'text-meta', 'font-semibold', 'text-muted')
  expect(screen.getByText(/2 tokens in/)).toHaveClass('text-meta')
})
