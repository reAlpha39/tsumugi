import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { FamilyNameProposal, LinesPage } from '../../types'
import { character, familyProposal } from './characterFixtures'
import { FamilyNameDetail } from './FamilyNameDetail'

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
})

const kazuto = character({ id: 1, name_jp: '一登', name_en: 'Ichito', given_en: 'Ichito' })

function show(proposal: FamilyNameProposal, over: { error?: string | null; busy?: boolean } = {}) {
  const props = { slug: 's', proposal, character: kazuto, busy: false, error: null, onAccept: vi.fn(), onReject: vi.fn(), onRestore: vi.fn(), ...over }
  render(<MemoryRouter><FamilyNameDetail {...props} /></MemoryRouter>)
  return props
}
const fact = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling as HTMLElement

test('shows the key, the line count, the character and the Japanese name it becomes', () => {
  show(familyProposal({ id: 7 }))
  expect(screen.getByRole('heading', { name: '常坂一登' })).toBeInTheDocument()
  expect(screen.getByText('常坂一登', { selector: '.ja-name' })).toHaveAttribute('lang', 'ja')
  expect(fact('Lines')).toHaveTextContent('22 lines')
  expect(fact('Character')).toHaveTextContent('一登 (Ichito)')
  expect(screen.getByRole('link', { name: /一登/ })).toHaveAttribute('href', '/?tab=characters&item=c1')
  expect(fact('Japanese name after')).toHaveTextContent('常坂 一登')
})

test('Accept sends the family name as edited', async () => {
  const p = show(familyProposal({ id: 7 }))
  const field = screen.getByLabelText('Family name')
  expect(field).toHaveValue('Tokisaka')
  await userEvent.clear(field)
  await userEvent.type(field, 'Tokizaka')
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(p.onAccept).toHaveBeenCalledWith({ family_en: 'Tokizaka' })
})

test('Accept is disabled while the family name is blank', async () => {
  show(familyProposal({ id: 7 }))
  await userEvent.clear(screen.getByLabelText('Family name'))
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled()
})

test('Reject calls onReject', async () => {
  const p = show(familyProposal({ id: 7 }))
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(p.onReject).toHaveBeenCalled()
})

test('a rejected proposal shows Restore only', async () => {
  const p = show(familyProposal({ id: 7, status: 'rejected' }))
  expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Reject' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
  expect(p.onRestore).toHaveBeenCalled()
})

test('the server error shows in the error slot', () => {
  show(familyProposal({ id: 7 }), { error: '"一登" changed since the proposal' })
  expect(screen.getByRole('alert')).toHaveTextContent('"一登" changed since the proposal')
})
