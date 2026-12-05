import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import type { CharacterProposal } from '../../types'
import { characterProposal } from './characterFixtures'
import { StyleChange } from './StyleChange'

const make = (over: Partial<CharacterProposal> = {}, payload: Partial<CharacterProposal['payload']> = {}) =>
  characterProposal({ id: 7, key: '莉亜', samples: [{ line_id: 91, file_path: 'a.ks', ordinal: 3, source: '「そうね」', translation: '"I suppose."' }], ...over }, { style: 'Calm and dry.', ...payload })

function show(proposal: CharacterProposal, over: Partial<Parameters<typeof StyleChange>[0]> = {}) {
  const props = { slug: 's', proposal, busy: false, onAccept: vi.fn(), onReject: vi.fn(), onRestore: vi.fn(), onDirtyChange: vi.fn(), focused: false, ...over }
  render(<MemoryRouter><StyleChange {...props} /></MemoryRouter>)
  return props
}

test('the proposed style is inside ins, with its sample lines', () => {
  show(make())
  expect(screen.getByText('Calm and dry.').closest('ins')).toHaveClass('bg-add-strong')
  expect(screen.getByText('「そうね」')).toHaveAttribute('lang', 'ja')
  expect(screen.getByText('"I suppose."')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open line #91' })).toBeInTheDocument()
})

test('Accept sends no edit', async () => {
  const p = show(make())
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(p.onAccept).toHaveBeenCalledWith()
})

test('Edit, then accept sends the edited text and reports dirty', async () => {
  const p = show(make())
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  const box = screen.getByRole('textbox')
  expect(box).toHaveValue('Calm and dry.')
  await userEvent.type(box, ' Warm.')
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(p.onAccept).toHaveBeenCalledWith('Calm and dry. Warm.')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
})

test('a flagged proposal reads "Flagged by the judge: <gate>", else the reason', () => {
  show(make({ status: 'flagged' }, { judged: { verdict: 'flag', reason: 'r', gate: 'Names Kazuto-kun.' } }))
  expect(screen.getByText('Flagged by the judge: Names Kazuto-kun.')).toBeInTheDocument()
})

test('"Flagged by the name check: …" for the runner name check', () => {
  show(make({ status: 'flagged' }, { judged: { verdict: 'flag', reason: 'Reads Kazuto.', runner: 'name check' } }))
  expect(screen.getByText('Flagged by the name check: Reads Kazuto.')).toBeInTheDocument()
})

test('a rejected one shows Restore and no Accept', async () => {
  const p = show(make({ status: 'rejected' }))
  expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
  expect(p.onRestore).toHaveBeenCalled()
})

test('busy disables every button', () => {
  show(make(), { busy: true })
  for (const name of ['Accept', 'Edit, then accept', 'Reject']) expect(screen.getByRole('button', { name })).toBeDisabled()
})

test('in edit, Accept is disabled while the text is blank', async () => {
  show(make())
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  await userEvent.clear(screen.getByRole('textbox'))
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
  await userEvent.type(screen.getByRole('textbox'), '   ')
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
  await userEvent.type(screen.getByRole('textbox'), 'x')
  expect(screen.getByRole('button', { name: 'Accept' })).toBeEnabled()
})

test('busy in edit disables the textarea, Accept and Cancel', async () => {
  const proposal = make()
  const props = { slug: 's', proposal, busy: false, onAccept: vi.fn(), onReject: vi.fn(), onRestore: vi.fn(), onDirtyChange: vi.fn(), focused: false }
  const { rerender } = render(<MemoryRouter><StyleChange {...props} /></MemoryRouter>)
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  rerender(<MemoryRouter><StyleChange {...props} busy /></MemoryRouter>)
  expect(screen.getByRole('textbox')).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled()
})

test('Edit, then accept sends the trimmed text', async () => {
  const p = show(make())
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  await userEvent.type(screen.getByRole('textbox'), '  ')
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(p.onAccept).toHaveBeenCalledWith('Calm and dry.')
})
