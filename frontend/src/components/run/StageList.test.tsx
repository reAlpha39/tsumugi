import { render, screen, within } from '@testing-library/react'
import { StageList } from './StageList'
import { job } from '../../test/factories'
import type { JobStage } from '../../types'

const stage = (key: string, label: string, state: JobStage['state'], done: number | null, total: number | null): JobStage => ({
  key,
  label,
  state,
  done,
  total,
})
const stages = () => [
  stage('draft', 'Draft', 'done', 10, 10),
  stage('qc', 'QC', 'done', 10, null),
  stage('review', 'Review', 'current', 4, 10),
  stage('fluency', 'Fluency', 'waiting', null, null),
]

test('lists every stage with its count and marks done and current ones', () => {
  render(<StageList job={job({ status: 'running', stages: stages() })} />)
  const section = screen.getByRole('region', { name: 'Stages' })
  const items = within(section).getAllByRole('listitem')
  expect(items).toHaveLength(4)
  expect(within(section).getAllByLabelText('done')).toHaveLength(2)
  expect(items[2]).toHaveAttribute('aria-current', 'step')
  expect(items[2]).toHaveTextContent('4 of 10')
  expect(items[2]).toHaveClass('text-indigo', 'font-medium')
  expect(items[0]).not.toHaveAttribute('aria-current')
  expect(items[3]).not.toHaveAttribute('aria-current')
})

test('Read-through is listed with its count', () => {
  render(<StageList job={job({ status: 'running', stages: [stage('route_review', 'Read-through', 'current', 412, 1457)] })} />)
  const item = screen.getByRole('listitem')
  expect(item).toHaveTextContent('Read-through412 of 1,457')
  expect(item).toHaveAttribute('aria-current', 'step')
})

test('a Read-through that read nothing says Skipped, without a tick or a count', () => {
  render(<StageList job={job({ status: 'done', stages: [stage('route_review', 'Read-through', 'skipped', 0, 67)] })} />)
  const item = screen.getByRole('listitem')
  expect(item).toHaveTextContent(/^Read-throughSkipped$/)
  expect(item).toHaveClass('text-muted')
  expect(screen.queryByLabelText('done')).toBeNull()
})

test('a paused run marks no stage current', () => {
  render(<StageList job={job({ status: 'paused', stages: stages() })} />)
  const items = within(screen.getByRole('region', { name: 'Stages' })).getAllByRole('listitem')
  expect(items.some((i) => i.hasAttribute('aria-current'))).toBe(false)
  expect(items[2]).not.toHaveClass('text-indigo')
})

test('shows no fallback line: it lives in This run', () => {
  render(
    <StageList job={job({ status: 'running', stages: stages(), summary: { fallback: { answered: 1200, blocked: 3, failed: 2 } } })} />,
  )
  expect(screen.queryByText(/fallback/)).toBeNull()
})

test('no stages renders nothing', () => {
  const { container } = render(<StageList job={job({ stages: [] })} />)
  expect(container).toBeEmptyDOMElement()
  const none = render(<StageList job={null} />)
  expect(none.container).toBeEmptyDOMElement()
})
