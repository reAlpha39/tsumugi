import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import { styleGuideProposal } from '../../test/factories'
import type { StyleGuideProposal } from '../../types'
import { GuideAddition } from './GuideAddition'

const make = (over: Partial<StyleGuideProposal> = {}, payload: Partial<StyleGuideProposal['payload']> = {}) =>
  styleGuideProposal(4, {
    note: 'Seen in most scenes.',
    payload: { rules: ['- Keep honorifics.', '- Use present tense.'], sample_line_ids: [38, 336, 2210], ...payload },
    ...over,
  })

function show(proposal: StyleGuideProposal, over: Partial<Parameters<typeof GuideAddition>[0]> = {}) {
  const props = { slug: 's', proposal, leaving: false, busy: false, locked: false, error: null, onAdd: vi.fn(), onReject: vi.fn(), onDirtyChange: vi.fn(), ...over }
  render(<MemoryRouter><GuideAddition {...props} /></MemoryRouter>)
  return props
}

test('shows the rule, the note with line links and the three buttons', () => {
  show(make())
  expect(screen.getByText(/- Keep honorifics\./)).toHaveClass('border-l-2', 'whitespace-pre-wrap')
  expect(screen.getByText(/Will be added to Project rules\./)).toBeInTheDocument()
  expect(screen.getByText(/Reference's note: Seen in most scenes\./)).toBeInTheDocument()
  expect(screen.getByText(/Lines/)).toBeInTheDocument()
  expect(['#38', '#336', '#2210'].map((id) => screen.getByRole('link', { name: `Open line ${id}` }))).toHaveLength(3)
  for (const name of ['Add to guide', 'Edit, then add', 'Reject']) expect(screen.getByRole('button', { name })).toBeEnabled()
})

test('the note line leaves out Reference\'s note when there is none', () => {
  show(make({ note: null }, { sample_line_ids: [] }))
  expect(screen.getByText(/Will be added to Project rules\./)).toBeInTheDocument()
  expect(screen.queryByText(/Reference's note/)).toBeNull()
  expect(screen.queryByText(/Lines/)).toBeNull()
})

test('Add to guide calls onAdd with no edit', async () => {
  const p = show(make())
  await userEvent.click(screen.getByRole('button', { name: 'Add to guide' }))
  expect(p.onAdd).toHaveBeenCalledWith()
})

test('Edit, then add sends the edited lines as rules', async () => {
  const p = show(make())
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then add' }))
  const box = screen.getByRole('textbox', { name: 'Rule' })
  expect(box).toHaveValue('- Keep honorifics.\n- Use present tense.')
  await userEvent.clear(box)
  await userEvent.type(box, 'Keep honorifics.{enter}- Never explain jokes.')
  await userEvent.click(screen.getByRole('button', { name: 'Add' }))
  expect(p.onAdd).toHaveBeenCalledWith({ rules: ['- Keep honorifics.', '- Never explain jokes.'] })
})

test('Add is disabled while the edit is blank', async () => {
  show(make())
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then add' }))
  await userEvent.clear(screen.getByRole('textbox', { name: 'Rule' }))
  expect(screen.getByRole('button', { name: 'Add' })).toBeDisabled()
  await userEvent.type(screen.getByRole('textbox', { name: 'Rule' }), ' - ')
  expect(screen.getByRole('button', { name: 'Add' })).toBeDisabled()
})

test('Edit, then add reports dirty, and Cancel clears it', async () => {
  const p = show(make())
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then add' }))
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(false)
  await userEvent.type(screen.getByRole('textbox', { name: 'Rule' }), ' x')
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(false)
  expect(screen.getByRole('button', { name: 'Add to guide' })).toBeInTheDocument()
})

test('a legacy addition shows its text and Will replace the guide., and Edit then add sends text', async () => {
  const p = show(make({ note: null }, { rules: undefined, text: 'Whole new guide.', sample_line_ids: [] }))
  expect(screen.getByText('Whole new guide.')).toBeInTheDocument()
  expect(screen.getByText(/Will replace the guide\./)).toBeInTheDocument()
  expect(screen.queryByText(/Project rules/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then add' }))
  const box = screen.getByRole('textbox', { name: 'Rule' })
  expect(box).toHaveValue('Whole new guide.')
  await userEvent.type(box, ' More.')
  await userEvent.click(screen.getByRole('button', { name: 'Add' }))
  expect(p.onAdd).toHaveBeenCalledWith({ text: 'Whole new guide. More.' })
})

test('every button is disabled while locked', async () => {
  show(make(), { locked: true })
  for (const name of ['Add to guide', 'Edit, then add', 'Reject']) expect(screen.getByRole('button', { name })).toBeDisabled()
})

test('the box leaves with ref-leaving and shows the error inside', () => {
  show(make(), { leaving: true, error: 'Over the limit.' })
  expect(screen.getByRole('alert')).toHaveTextContent('Over the limit.')
  expect(screen.getByRole('alert').closest('.ref-leaving')).not.toBeNull()
})
