import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { CharacterProposal, LinesPage } from '../../types'
import { characterProposal } from './characterFixtures'
import { NewCharacterView } from './NewCharacterView'

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
})

const make = (over: Partial<CharacterProposal> = {}, payload: Partial<CharacterProposal['payload']> = {}) =>
  characterProposal({ id: 7, key: '店長', ...over }, { is_new: true, name: 'Manager', style: 'Brisk.', line_count: 12, ...payload })

function show(proposal: CharacterProposal) {
  const props = { slug: 's', proposal, busy: false, error: null, onAccept: vi.fn(), onEditThenAccept: vi.fn(), onReject: vi.fn(), onRestore: vi.fn() }
  render(<MemoryRouter><NewCharacterView {...props} /></MemoryRouter>)
  return props
}
const fact = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling as HTMLElement

test('the heading is the key over the proposed English, with Accept, Edit then accept, Reject', async () => {
  const p = show(make())
  const labels = [...document.querySelectorAll('dl dt')].slice(0, 2).map((d) => d.textContent)
  expect(labels).toEqual(['Japanese', 'English'])
  expect(screen.getByText('店長', { selector: '.ja-name' })).toBeInTheDocument()
  expect(screen.getAllByText('Manager').length).toBeGreaterThan(0)
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(p.onAccept).toHaveBeenCalled()
  expect(p.onEditThenAccept).toHaveBeenCalled()
  expect(p.onReject).toHaveBeenCalled()
  expect(api.getLines).toHaveBeenCalledWith('s', expect.objectContaining({ speaker: '店長' }))
})

test('facts show Given name and Name box from the proposal and Gender none', () => {
  show(make())
  expect(fact('Family name')).toHaveTextContent('none')
  expect(fact('Given name')).toHaveTextContent('Manager')
  expect(fact('Name box')).toHaveTextContent('Manager')
  expect(fact('Gender')).toHaveTextContent('none')
  expect(fact('Speaker tags')).toHaveTextContent('店長')
  expect(fact('Lines')).toHaveTextContent('12 lines')
  expect(screen.getByText('Brisk.')).toBeInTheDocument()
})

test('a rejected proposal shows Restore only', async () => {
  const p = show(make({ status: 'rejected' }))
  expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Reject' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
  expect(p.onRestore).toHaveBeenCalled()
})

test('a flagged one shows the reason', () => {
  show(make({ status: 'flagged' }, { judged: { runner: 'name check', reason: 'r', gate: 'Reads Tenchou elsewhere.' } } as never))
  expect(screen.getByText('Flagged by the name check: Reads Tenchou elsewhere.')).toBeInTheDocument()
})
