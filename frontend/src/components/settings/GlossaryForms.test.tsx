import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import * as api from '../../services/api'
import type { GlossaryOut } from '../../types'
import { GlossaryForms } from './GlossaryForms'
import { findToast, mountToaster, toastTone } from '../../test/toast'

beforeEach(mountToaster)

const entry: GlossaryOut = {
  id: 2, source_term: '桜', target_term: 'cherry tree', category: 'other', notes: 'Use for the plant', kind: 'flexible',
  forms: [
    { id: 3, text: 'sakura', when_note: 'Use when retaining the Japanese term', status: 'listed', origin: 'owner', line_id: null, reason: null, draft_note: null },
    { id: 4, text: 'bloom', when_note: 'A pending context', status: 'pending', origin: 'agent', line_id: 8, reason: 'The line describes a flower', draft_note: 'flowering' },
  ], note_count: 1,
}

test('shows the main form and listed and pending forms with editable notes', async () => {
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([{ line_id: 5, note: 'Use for the plant', created_at: '2026-11-06T00:00:00Z' }])
  render(<GlossaryForms slug="s" entry={entry} onChanged={() => {}} />)
  expect(api.getPendingForms).not.toHaveBeenCalled()
  expect(await screen.findByText('cherry tree')).toBeInTheDocument()
  expect(screen.getByLabelText('When to use cherry tree')).toHaveValue('Use for the plant')
  expect(screen.getByLabelText('When to use sakura')).toHaveValue('Use when retaining the Japanese term')
  expect(screen.getByLabelText('When to use bloom')).toHaveValue('A pending context')
  expect(screen.getByText('Pending')).toBeInTheDocument()
})

test('Add form posts the text and when note', async () => {
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  const add = vi.spyOn(api, 'addGlossaryForm').mockResolvedValue(entry.forms[0])
  render(<GlossaryForms slug="s" entry={entry} onChanged={() => {}} />)
  await userEvent.type(await screen.findByLabelText('New form'), ' sakura blossom ')
  await userEvent.type(screen.getByLabelText('When to use new form'), ' in poetry ')
  await userEvent.click(screen.getByRole('button', { name: 'Add form' }))
  expect(add).toHaveBeenCalledWith('s', 2, { text: ' sakura blossom ', when_note: ' in poetry ' })
  expect(await findToast()).toHaveTextContent('Form added.')
})

test('shows the server reason when the form cap is reached', async () => {
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'addGlossaryForm').mockRejectedValue(new api.ApiError(409, { detail: 'entry already has 4 forms' }))
  render(<GlossaryForms slug="s" entry={entry} onChanged={() => {}} />)
  await userEvent.type(await screen.findByLabelText('New form'), 'another form')
  await userEvent.click(screen.getByRole('button', { name: 'Add form' }))
  expect(await findToast()).toHaveTextContent('entry already has 4 forms')
  expect(toastTone()).toBe('error')
})

test('removes a listed form then notifies the editor', async () => {
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  const remove = vi.spyOn(api, 'removeGlossaryForm').mockResolvedValue(undefined)
  const onChanged = vi.fn()
  render(<GlossaryForms slug="s" entry={entry} onChanged={onChanged} />)
  const form = screen.getByLabelText('When to use sakura').closest('li')!
  await userEvent.click(within(form).getByRole('button', { name: 'Remove sakura' }))
  await waitFor(() => expect(remove).toHaveBeenCalledWith('s', 3))
  expect(onChanged).toHaveBeenCalledOnce()
})

test.each([
  ['Keep bloom', 'bloom', 'keepGlossaryForm'],
  ['Remove sakura', 'sakura', 'removeGlossaryForm'],
] as const)('%s refreshes a form removed in another tab', async (action, staleText, method) => {
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, method).mockRejectedValue(new api.ApiError(404, { detail: 'form not found' }))
  const onChanged = vi.fn()
  const { rerender } = render(<GlossaryForms slug="s" entry={entry} onChanged={onChanged} />)
  await userEvent.click(screen.getByRole('button', { name: action }))
  await waitFor(() => expect(onChanged).toHaveBeenCalledOnce())
  rerender(<GlossaryForms slug="s" entry={{ ...entry, forms: entry.forms.filter((form) => form.text !== staleText) }} onChanged={onChanged} />)
  expect(await findToast()).toHaveTextContent('That form was already removed.')
  expect(toastTone()).toBe('warning')
  expect(screen.queryByText(staleText)).not.toBeInTheDocument()
})

test.each(['Save note', 'Keep bloom', 'Add form'])('%s protects its submitted inputs while the request is pending', async (action) => {
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  let resolve!: (value: typeof entry.forms[number]) => void
  const response = new Promise<typeof entry.forms[number]>((done) => { resolve = done })
  vi.spyOn(api, 'updateGlossaryForm').mockReturnValue(response)
  vi.spyOn(api, 'keepGlossaryForm').mockReturnValue(response)
  vi.spyOn(api, 'addGlossaryForm').mockReturnValue(response)
  render(<GlossaryForms slug="s" entry={entry} onChanged={() => {}} />)
  if (action === 'Add form') await userEvent.type(screen.getByLabelText('New form'), 'draft')
  await userEvent.click(screen.getByRole('button', { name: action }))
  const inputs = action === 'Add form' ? ['New form', 'When to use new form'] : [action === 'Save note' ? 'When to use sakura' : 'When to use bloom']
  for (const label of inputs) expect(screen.getByLabelText(label)).toBeDisabled()
  resolve(entry.forms[0])
  await waitFor(() => expect(screen.getByLabelText(inputs[0])).toBeEnabled())
})

const judged: GlossaryOut = {
  ...entry,
  forms: [
    { id: 5, text: 'cherry blossom', when_note: 'In spring scenes', status: 'listed', origin: 'judge', line_id: 31, reason: 'Draft used it for the flower', draft_note: null },
    { id: 6, text: 'sakura tree', when_note: '', status: 'suggested', origin: 'judge', line_id: 32, reason: '', draft_note: null },
  ],
}

test('a judge-added form says so, with its reason and a link to the line', async () => {
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  render(<MemoryRouter><GlossaryForms slug="s" entry={judged} onChanged={() => {}} /></MemoryRouter>)
  const form = screen.getByLabelText('When to use cherry blossom').closest('li')!
  expect(within(form).getByText('Added by the judge')).toBeInTheDocument()
  expect(within(form).getByText('Draft used it for the flower')).toBeInTheDocument()
  expect(within(form).getByRole('link', { name: '#31' })).toHaveAttribute('href', '/p/s/lines?line=31')
})

test('an owner form shows no judge text', async () => {
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  render(<GlossaryForms slug="s" entry={entry} onChanged={() => {}} />)
  expect(screen.queryByText('Added by the judge')).not.toBeInTheDocument()
})

test('a hint shows as a hint with Remove, not as a form with a note box', async () => {
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  const remove = vi.spyOn(api, 'removeGlossaryForm').mockResolvedValue(undefined)
  const onChanged = vi.fn()
  render(<MemoryRouter><GlossaryForms slug="s" entry={judged} onChanged={onChanged} /></MemoryRouter>)
  expect(screen.getByText('Hint: sakura tree')).toBeInTheDocument()
  expect(screen.queryByLabelText('When to use sakura tree')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Remove hint sakura tree' }))
  await waitFor(() => expect(remove).toHaveBeenCalledWith('s', 6))
  expect(onChanged).toHaveBeenCalledOnce()
})
