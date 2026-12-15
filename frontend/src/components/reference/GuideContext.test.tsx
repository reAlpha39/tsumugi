import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { contextProposal } from '../../test/factories'
import type { ContextProposal } from '../../types'
import { GuideContext } from './GuideContext'

const OPENING = 'This is the English localization of a fictional Japanese visual novel.'

function show(proposal: ContextProposal = contextProposal(5), over: Partial<Parameters<typeof GuideContext>[0]> = {}) {
  const props = { proposal, leaving: false, busy: false, locked: false, onAccept: vi.fn(), onReject: vi.fn(), onDirtyChange: vi.fn(), ...over }
  render(<GuideContext {...props} />)
  return props
}

test('shows old span struck and new text with opening', () => {
  show()
  expect(screen.getByText('A romance game.')).toHaveClass('line-through', 'bg-crimson-tint', 'text-crimson')
  expect(screen.getByText(`${OPENING} A school romance set in a seaside town.`)).toHaveClass('bg-moss-tint', 'text-moss-ink')
})

test('leaves out the old line when the guide has no Context text', () => {
  show(contextProposal(5, { payload: { text: 'New.', replaces: '', sample_line_ids: [] } }))
  expect(document.querySelector('.line-through')).toBeNull()
})

test('accept sends no edit', async () => {
  const p = show()
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(p.onAccept).toHaveBeenCalledWith()
})

test('edit then accept sends the edited text', async () => {
  const p = show()
  await userEvent.click(screen.getByRole('button', { name: 'Edit then accept' }))
  const box = screen.getByRole('textbox', { name: 'Context' })
  expect(box).toHaveValue('A school romance set in a seaside town.')
  await userEvent.clear(box)
  await userEvent.type(box, 'A ghost story.')
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(p.onAccept).toHaveBeenCalledWith({ text: 'A ghost story.' })
})

test('Accept is disabled while the edit is blank', async () => {
  show()
  await userEvent.click(screen.getByRole('button', { name: 'Edit then accept' }))
  await userEvent.clear(screen.getByRole('textbox', { name: 'Context' }))
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
})

test('Cancel leaves the edit and reports it clean', async () => {
  const p = show()
  await userEvent.click(screen.getByRole('button', { name: 'Edit then accept' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Context' }), ' More.')
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('textbox')).toBeNull()
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('buttons disabled while locked', () => {
  show(contextProposal(5), { locked: true })
  for (const name of ['Accept', 'Edit then accept', 'Reject']) expect(screen.getByRole('button', { name })).toBeDisabled()
})

test('buttons disabled while busy', () => {
  show(contextProposal(5), { busy: true })
  for (const name of ['Accept', 'Edit then accept', 'Reject']) expect(screen.getByRole('button', { name })).toBeDisabled()
})

test('reject calls onReject', async () => {
  const p = show()
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(p.onReject).toHaveBeenCalled()
})

test('the box leaves with ref-leaving', () => {
  show(contextProposal(5), { leaving: true })
  expect(screen.getByText('A romance game.').closest('.ref-leaving')).not.toBeNull()
})
