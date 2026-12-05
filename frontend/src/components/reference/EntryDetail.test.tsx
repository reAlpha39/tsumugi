import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { LinesPage } from '../../types'
import { entry, flag, listed, origin, pendingForm } from './entryFixtures'
import { EntryDetail, type EntryDetailProps } from './EntryDetail'

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
  vi.spyOn(api, 'getLineDetail').mockRejectedValue(new Error('none'))
  window.HTMLElement.prototype.scrollIntoView = vi.fn()
})

const lastItem = () => screen.getAllByRole('listitem').at(-1)!

function show(over: Partial<EntryDetailProps> = {}) {
  const props: EntryDetailProps = {
    slug: 's', entry: entry(), origin: null, forms: [], flags: [], focus: {}, busy: false, error: null,
    onKeep: vi.fn(), onRollBackForm: vi.fn(), onRemoveForm: vi.fn(), onDismissFlag: vi.fn(), onRollBack: vi.fn(),
    onEdit: vi.fn(), onDelete: vi.fn(), onDirtyChange: vi.fn(), ...over,
  }
  render(<MemoryRouter><EntryDetail {...props} /></MemoryRouter>)
  return props
}

test('a fixed entry shows the pair, the facts strip and Note none', () => {
  show()
  expect(screen.getByText('Japanese')).toBeInTheDocument()
  expect(screen.getByText('English')).toBeInTheDocument()
  expect(screen.getByText('常連さん')).toBeInTheDocument()
  expect(screen.getByText('regular')).toBeInTheDocument()
  expect(screen.getByText('Category')).toBeInTheDocument()
  expect(screen.getByText('Kind')).toBeInTheDocument()
  expect(screen.getByText('Note')).toBeInTheDocument()
  expect(screen.getByText('none')).toHaveClass('text-muted')
  expect(screen.queryByText('Forms')).not.toBeInTheDocument()
})

test('a fixed entry with a note shows it, and Edit and Delete call their handlers', async () => {
  const p = show({ entry: entry({ notes: 'The cafe usual' }) })
  expect(screen.getByText('The cafe usual')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }))
  expect(p.onEdit).toHaveBeenCalled()
  expect(p.onDelete).toHaveBeenCalled()
})

test('a flexible entry shows Forms instead of Note; a fixed one with a new form also shows Forms', () => {
  show({ entry: entry({ kind: 'flexible' }) })
  expect(screen.getByText('Forms')).toBeInTheDocument()
  expect(screen.queryByText('Note')).not.toBeInTheDocument()
})

test('a fixed entry with a new form shows Forms and the form box', () => {
  show({ forms: [pendingForm(92, 'patron')] })
  expect(screen.getByText('Forms')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Keep' })).toBeInTheDocument()
})

test('a flag box has the crimson outline, the wanted form, the reason, the line link and Dismiss', async () => {
  const f = flag(5, 'patron')
  const p = show({ flags: [f] })
  const box = screen.getByText('Flagged by the judge').closest('div')!
  expect(box).toHaveClass('bg-bad-bg')
  expect(within(box).getByText('patron')).toHaveClass('font-semibold')
  expect(within(box).getByText('Not the same person')).toBeInTheDocument()
  expect(within(box).getByRole('link', { name: 'Open line #51' })).toBeInTheDocument()
  await userEvent.click(within(box).getByRole('button', { name: 'Dismiss' }))
  expect(p.onDismissFlag).toHaveBeenCalledWith(f)
})

test('hints show with Remove when the judge suggested a form', async () => {
  const p = show({ entry: entry({ forms: [listed(4, 'regular guest', { status: 'suggested' })] }) })
  expect(screen.getByText('Hints')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
  expect(p.onRemoveForm).toHaveBeenCalledWith(expect.objectContaining({ id: 4 }))
})

test('one entry with a new form and a flag: the focus names the box that is scrolled into view once', () => {
  const scroll = vi.fn()
  window.HTMLElement.prototype.scrollIntoView = scroll
  show({ forms: [pendingForm(92, 'patron')], flags: [flag(5, 'patron')], focus: { flag: 5 } })
  const flagBox = screen.getByText('Flagged by the judge').closest('div')!
  expect(flagBox).toHaveClass('ref-arrived')
  expect(lastItem()).not.toHaveClass('ref-arrived')
  expect(scroll).toHaveBeenCalledTimes(1)
  expect(scroll).toHaveBeenCalledWith({ block: 'center' })
})

test('the focused new form box is the one highlighted', () => {
  show({ forms: [pendingForm(92, 'patron')], flags: [flag(5, 'patron')], focus: { form: 92 } })
  expect(lastItem()).toHaveClass('ref-arrived')
  expect(screen.getByText('Flagged by the judge').closest('div')).not.toHaveClass('ref-arrived')
})

test('an error shows its text in the card, and the History section follows the origin', () => {
  show({ error: 'The entry was changed elsewhere.', origin: origin() })
  expect(screen.getByRole('alert')).toHaveTextContent('The entry was changed elsewhere.')
  expect(screen.getByText('History')).toBeInTheDocument()
})

test('Delete asks for a confirm before deleting', async () => {
  const p = show()
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(p.onDelete).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
  expect(p.onDelete).not.toHaveBeenCalled()
})
