import { render, screen, within } from '@testing-library/react'
import { StepThread } from './StepThread'

const steps = [
  { title: 'First', state: 'done' as const, children: <p>one</p> },
  { title: 'Second', state: 'failed' as const, children: <p>two</p> },
  { title: 'Third', state: 'future' as const, children: <p>three</p> },
  { title: 'Fourth', state: 'active' as const, children: <p>four</p> },
]

test('is an ordered list with one item per step', () => {
  render(<StepThread steps={steps} />)
  const list = screen.getByRole('list')
  expect(list.tagName).toBe('OL')
  expect(list).toHaveAttribute('role', 'list')
  expect(within(list).getAllByRole('listitem')).toHaveLength(4)
  expect(screen.getByRole('heading', { name: 'First' })).toBeInTheDocument()
  expect(screen.getByText('three')).toBeInTheDocument()
})

test('a done step has the check and says Done', () => {
  render(<StepThread steps={steps} />)
  const item = screen.getAllByRole('listitem')[0]
  expect(item.querySelector('svg')).not.toBeNull()
  expect(within(item).getByText('Done')).toHaveClass('sr-only')
})

test('a failed step has a bang knot and says Failed', () => {
  render(<StepThread steps={steps} />)
  const item = screen.getAllByRole('listitem')[1]
  expect(within(item).getByText('!')).toBeInTheDocument()
  expect(within(item).getByText('Failed')).toBeInTheDocument()
})

test('future and active steps say so, and only future titles are muted', () => {
  render(<StepThread steps={steps} />)
  const [, , future, active] = screen.getAllByRole('listitem')
  expect(within(future).getByText('Not started')).toBeInTheDocument()
  expect(within(active).getByText('Current step')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Third' })).toHaveClass('text-muted')
  expect(screen.getByRole('heading', { name: 'Fourth' })).not.toHaveClass('text-muted')
})

test('the knots carry the step numbers and are hidden from screen readers', () => {
  render(<StepThread steps={steps} />)
  const knot = within(screen.getAllByRole('listitem')[2]).getByText('3')
  expect(knot).toHaveAttribute('aria-hidden', 'true')
})
