import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../../services/api'
import type { PendingForm, TermNoteOut } from '../../types'
import { PendingForms } from './PendingForms'

const listed: PendingForm = {
  id: 10, entry_id: 1, source_term: '秤事', main_form: 'Hakarigoto', text: 'Hakarigoto ritual',
  when_note: '', status: 'pending', origin: 'fluency', line_id: 42,
  reason: 'Used in a different context', draft_note: 'This refers to the ceremony.',
}
const nextForm: PendingForm = { ...listed, id: 11, text: 'Hakarigoto ceremony', line_id: 43, reason: 'A better fit' }

describe('PendingForms', () => {
  beforeEach(() => { vi.restoreAllMocks(); vi.spyOn(api, 'getGlossary').mockResolvedValue([]) })

  it('shows pending details and requires a when-note before keeping the form', async () => {
    vi.spyOn(api, 'getPendingForms').mockResolvedValue([listed, nextForm])
    vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
    const keep = vi.spyOn(api, 'keepGlossaryForm').mockResolvedValue({ ...listed, status: 'listed' })
    vi.spyOn(api, 'removeGlossaryForm').mockResolvedValue()
    render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)

    const card = await screen.findByRole('article', { name: /秤事/ })
    expect(within(card).getByText('Main form: Hakarigoto')).toBeInTheDocument()
    expect(within(card).getByText('New form: Hakarigoto ritual')).toBeInTheDocument()
    expect(within(card).getAllByText('Fluency')).toHaveLength(2)
    expect(within(card).getByText('Used in a different context')).toBeInTheDocument()
    expect(within(card).getAllByText('This refers to the ceremony.')).toHaveLength(2)
    expect(within(card).getByRole('link', { name: '#42' })).toHaveAttribute('href', '/p/dc5/lines?line=42')

    const when = within(card).getAllByLabelText('When should this form be used?')[0]
    expect(within(card).getAllByRole('button', { name: 'Keep' })[0]).toBeDisabled()
    expect(keep).not.toHaveBeenCalled()
    await userEvent.type(when, 'In the ritual context')
    await userEvent.click(within(card).getAllByRole('button', { name: 'Keep' })[0])
    expect(keep).toHaveBeenCalledWith('dc5', 10, { when_note: 'In the ritual context' })

    await userEvent.click(within(card).getAllByRole('button', { name: 'Roll back' })[0])
    expect(api.removeGlossaryForm).toHaveBeenCalledWith('dc5', 10)
  })

  it('loads Draft notes newest first under each flexible entry', async () => {
    vi.spyOn(api, 'getPendingForms').mockResolvedValue([listed])
    const notes: TermNoteOut[] = [
      { line_id: 40, note: 'Older note', created_at: '2026-11-01T00:00:00Z' },
      { line_id: 42, note: 'Newer note', created_at: '2026-11-02T00:00:00Z' },
    ]
    vi.spyOn(api, 'getTermNotes').mockResolvedValue(notes)
    render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
    const card = await screen.findByRole('article', { name: /秤事/ })
    const text = await within(card).findByText('Newer note')
    expect(text.compareDocumentPosition(within(card).getByText('Older note')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(api.getTermNotes).toHaveBeenCalledWith('dc5', 1)
  })

  it('shows an empty state when there are no pending forms', async () => {
    vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
    render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
    expect(await screen.findByText('No pending forms.')).toBeInTheDocument()
  })

  it.each(['keep', 'remove'] as const)('refreshes the list after a stale %s', async action => {
    vi.spyOn(api, 'getPendingForms').mockResolvedValueOnce([listed]).mockResolvedValueOnce([])
    vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
    const stale = new api.ApiError(404, { detail: 'Form no longer exists' })
    vi.spyOn(api, 'keepGlossaryForm').mockRejectedValue(stale)
    vi.spyOn(api, 'removeGlossaryForm').mockRejectedValue(stale)
    render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
    const card = await screen.findByRole('article', { name: /秤事/ })
    if (action === 'keep') {
      await userEvent.type(within(card).getByLabelText('When should this form be used?'), 'In this case')
      await userEvent.click(within(card).getByRole('button', { name: 'Keep' }))
    } else {
      await userEvent.click(within(card).getByRole('button', { name: 'Roll back' }))
    }
    expect(await screen.findByText('No pending forms.')).toBeInTheDocument()
    expect(api.getPendingForms).toHaveBeenCalledTimes(2)
  })
})


it('shows notes for flexible entries with no pending forms', async () => {
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([{ id: 2, source_term: '桜', target_term: 'sakura', category: 'other', notes: '', kind: 'flexible', forms: [], note_count: 1 }])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([{ line_id: 1, note: 'A note without pending forms', created_at: '2026-11-01' }])
  render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
  expect(await screen.findByText('A note without pending forms')).toBeInTheDocument()
})

it('shows Draft notes on a fixed entry, with how to make it flexible', async () => {
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([
    { id: 3, source_term: '秤事', target_term: 'Hakarigoto', category: 'concept', notes: '', kind: 'fixed', forms: [], note_count: 1 },
    { id: 4, source_term: '桜', target_term: 'sakura', category: 'other', notes: '', kind: 'fixed', forms: [], note_count: 0 },
  ])
  const notes = vi.spyOn(api, 'getTermNotes').mockResolvedValue([{ line_id: 7, note: 'Reads stiff in a joke', created_at: '2026-11-01' }])
  render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
  const card = await screen.findByRole('article', { name: /秤事/ })
  expect(within(card).getByText('Reads stiff in a joke')).toBeInTheDocument()
  expect(within(card).getByText(/Fixed entry: make it flexible in Settings > Glossary/)).toBeInTheDocument()
  expect(notes).toHaveBeenCalledTimes(1)  // an entry without notes is not asked for them
  expect(notes).toHaveBeenCalledWith('dc5', 3)
})

it('shows initial loading errors instead of the empty state', async () => {
  vi.spyOn(api, 'getPendingForms').mockRejectedValue(new Error('offline'))
  render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load pending forms')
  expect(screen.queryByText('No pending forms.')).not.toBeInTheDocument()
})

it('disables actions on every card while an update is in flight', async () => {
  vi.spyOn(api, 'getGlossary').mockResolvedValue([])
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([listed, { ...nextForm, entry_id: 2, source_term: '桜' }])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'removeGlossaryForm').mockReturnValue(new Promise(() => {}))
  render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
  const buttons = await screen.findAllByRole('button', { name: 'Roll back' })
  await userEvent.click(buttons[0])
  expect(buttons[1]).toBeDisabled()
})

test('an entry with a judge-added form or a hint shows them, and a hint can be removed', async () => {
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([{
    id: 2, source_term: '桜', target_term: 'sakura', category: 'other', notes: '', kind: 'flexible', note_count: 0,
    forms: [
      { id: 5, text: 'cherry blossom', when_note: 'spring', status: 'listed', origin: 'judge', line_id: 31, reason: 'Draft used it for the flower', draft_note: null },
      { id: 6, text: 'sakura tree', when_note: '', status: 'suggested', origin: 'judge', line_id: 32, reason: '', draft_note: null },
      { id: 7, text: 'bloom', when_note: 'x', status: 'listed', origin: 'owner', line_id: null, reason: null, draft_note: null },
    ],
  }])
  const remove = vi.spyOn(api, 'removeGlossaryForm').mockResolvedValue()
  render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
  const card = await screen.findByRole('article', { name: /桜/ })
  expect(within(card).getByText('Added by the judge')).toBeInTheDocument()
  expect(within(card).getByText(/cherry blossom/)).toBeInTheDocument()
  expect(within(card).getByText('Draft used it for the flower')).toBeInTheDocument()
  expect(within(card).getByRole('link', { name: '#31' })).toHaveAttribute('href', '/p/dc5/lines?line=31')
  expect(within(card).getByText('Hint: sakura tree')).toBeInTheDocument()
  expect(within(card).queryByText(/bloom/)).not.toBeInTheDocument()
  expect(screen.queryByText('No pending forms.')).not.toBeInTheDocument()
  await userEvent.click(within(card).getByRole('button', { name: 'Remove hint sakura tree' }))
  expect(remove).toHaveBeenCalledWith('dc5', 6)
})

test('an entry with only owner forms gets no card', async () => {
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([{
    id: 2, source_term: '桜', target_term: 'sakura', category: 'other', notes: '', kind: 'flexible', note_count: 0,
    forms: [{ id: 7, text: 'bloom', when_note: 'x', status: 'listed', origin: 'owner', line_id: null, reason: null, draft_note: null }],
  }])
  render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
  expect(await screen.findByText('No pending forms.')).toBeInTheDocument()
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
})

const judgeEntry = {
  id: 2, source_term: '桜', target_term: 'sakura', category: 'other', notes: '', kind: 'flexible' as const, note_count: 0,
  forms: [{ id: 5, text: 'cherry blossom', when_note: 'spring', status: 'listed' as const, origin: 'judge', line_id: 31, reason: 'Draft used it', draft_note: null }],
}

test('Roll back on a judge-added form deletes it and refreshes the list', async () => {
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  const glossary = vi.spyOn(api, 'getGlossary').mockResolvedValueOnce([judgeEntry]).mockResolvedValue([{ ...judgeEntry, forms: [] }])
  const remove = vi.spyOn(api, 'removeGlossaryForm').mockResolvedValue()
  render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
  await userEvent.click(await screen.findByRole('button', { name: 'Roll back cherry blossom' }))
  expect(remove).toHaveBeenCalledWith('dc5', 5)
  expect(await screen.findByText('No pending forms.')).toBeInTheDocument()
  expect(glossary).toHaveBeenCalledTimes(2)
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
})

test('Roll back on a judge-added form refreshes when another tab already removed it', async () => {
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValueOnce([judgeEntry]).mockResolvedValue([{ ...judgeEntry, forms: [] }])
  vi.spyOn(api, 'removeGlossaryForm').mockRejectedValue(new api.ApiError(404, { detail: 'glossary form not found' }))
  render(<MemoryRouter><PendingForms slug="dc5" /></MemoryRouter>)
  await userEvent.click(await screen.findByRole('button', { name: 'Roll back cherry blossom' }))
  expect(await screen.findByText('No pending forms.')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
