import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import type { IdentityProposal } from '../../types'
import { character, identityProposal } from './characterFixtures'
import { IdentityDetail } from './IdentityDetail'

const mizuha = character({ id: 1, name_jp: '桜来 瑞花', name_en: 'Sakuragi Mizuha' })

function show(proposal: IdentityProposal) {
  const props = { slug: 's', proposal, characters: [mizuha, null] as [typeof mizuha, null], busy: false, onAccept: vi.fn(), onReject: vi.fn(), onRestore: vi.fn(), onDirtyChange: vi.fn() }
  render(<MemoryRouter><IdentityDetail {...props} /></MemoryRouter>)
  return props
}

test('shows both names, links the character still there, and the reason', () => {
  show(identityProposal({ id: 3 }))
  expect(screen.getByRole('heading')).toHaveTextContent('桜来 瑞花 = 由岐子')
  expect(screen.getByRole('link', { name: /Sakuragi Mizuha/ })).toHaveAttribute('href', '/?tab=characters&item=c1')
  expect(screen.getByText('#5 says so.')).toBeInTheDocument()
})

test('Accept sends both notes as edited', async () => {
  const p = show(identityProposal({ id: 3 }))
  const [first] = screen.getAllByRole('textbox')
  await userEvent.clear(first)
  await userEvent.type(first, 'Her real name is 由岐子.')
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(p.onAccept).toHaveBeenCalledWith({ note_a: 'Her real name is 由岐子.', note_b: 'Same person as 瑞花.' })
})

test('an empty note disables Accept', async () => {
  show(identityProposal({ id: 3 }))
  await userEvent.clear(screen.getAllByRole('textbox')[1])
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
})

test('a rejected proposal offers Restore only', () => {
  show(identityProposal({ id: 3, status: 'rejected' }))
  expect(screen.getByRole('button', { name: 'Restore' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Accept' })).toBeNull()
})
