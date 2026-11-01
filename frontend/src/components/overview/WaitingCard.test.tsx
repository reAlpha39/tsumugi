import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { WaitingItem } from '../../types'
import { WaitingCard } from './WaitingCard'

const renderCard = (items: WaitingItem[]) =>
  render(
    <MemoryRouter>
      <WaitingCard slug="s" items={items} />
    </MemoryRouter>,
  )

test('lists only the waiting items it is given, each linking to its page', () => {
  renderCard([
    { kind: 'triage', count: 3, reason: null },
    { kind: 'reference', count: 2, reason: null },
    { kind: 'spot_check', count: 5, reason: null },
    { kind: 'patch', count: null, reason: 'not_built' },
  ])
  expect(screen.getByRole('heading', { level: 3, name: 'Waiting for you' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: '3 lines in Triage' })).toHaveAttribute('href', '/p/s/triage')
  expect(screen.getByRole('link', { name: '2 Reference proposals to review' })).toHaveAttribute('href', '/p/s/reference')
  expect(screen.getByRole('link', { name: '5 lines left to check in the Spot-check sample' })).toHaveAttribute('href', '/p/s/spot-check')
  expect(screen.getByRole('link', { name: 'The patch is not built yet' })).toHaveAttribute('href', '/p/s/patch')
  expect(screen.getAllByRole('listitem')).toHaveLength(4)
})

test('uses the singular for a count of one', () => {
  renderCard([
    { kind: 'triage', count: 1, reason: null },
    { kind: 'reference', count: 1, reason: null },
    { kind: 'spot_check', count: 1, reason: null },
  ])
  expect(screen.getByText('1 line in Triage')).toBeInTheDocument()
  expect(screen.getByText('1 Reference proposal to review')).toBeInTheDocument()
  expect(screen.getByText('1 line left to check in the Spot-check sample')).toBeInTheDocument()
})

test('says nothing is waiting for an empty list', () => {
  renderCard([])
  expect(screen.getByText('Nothing is waiting for you.')).toBeInTheDocument()
  expect(screen.queryByRole('list')).not.toBeInTheDocument()
})

test('patch items read not built and older than your changes', () => {
  renderCard([{ kind: 'patch', count: null, reason: 'stale' }])
  expect(screen.getByText('The patch is older than your latest translation changes')).toBeInTheDocument()
  expect(screen.queryByText('The patch is not built yet')).not.toBeInTheDocument()
})
