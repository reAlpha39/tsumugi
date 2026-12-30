import { fireEvent, render, screen } from '@testing-library/react'
import { line } from '../../test/factories'
import type { QcIssue } from '../../types'
import { ProblemBars } from './ProblemBars'

const error: QcIssue = { rule: 'TAG_PRESERVATION', message: 'A tag went missing', severity: 'error' }
const warning: QcIssue = { rule: 'BOX_OVERFLOW', message: 'Wraps to 4 lines', severity: 'warning' }

test('one bar per QC issue and flag, Auto-fix on QC bars', () => {
  const onAutofix = vi.fn()
  const target = line(1, { translation: 'x', qc_status: 'error', qc_issues: [error, warning], flags: [{ stage: 'review', note: 'Check the name' }] })
  render(<ProblemBars slug="s" line={target} disabled={false} onAutofix={onAutofix} onChanged={() => {}} />)
  expect(screen.getAllByRole('listitem')).toHaveLength(3)
  expect(screen.getByText('A tag went missing').closest('li')).toHaveClass('border-crimson')
  expect(screen.getByText('Wraps to 4 lines').closest('li')).toHaveClass('border-ochre')
  expect(screen.getByText('Check the name').closest('li')).toHaveClass('border-ochre')
  expect(screen.getByText('Review')).toBeInTheDocument()
  const autofix = screen.getAllByRole('button', { name: 'Auto-fix' })
  expect(autofix).toHaveLength(2)
  fireEvent.click(autofix[0])
  expect(onAutofix).toHaveBeenCalledTimes(1)
  expect(screen.getByRole('button', { name: 'Dismiss: Wraps to 4 lines' })).toBeInTheDocument()
})

test('held Auto-fix says why', () => {
  render(<ProblemBars slug="s" line={line(1, { qc_status: 'warning', qc_issues: [warning] })} disabled disabledReason="Save first" onAutofix={() => {}} onChanged={() => {}} />)
  expect(screen.getByRole('button', { name: 'Auto-fix' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Auto-fix' })).toHaveAttribute('title', 'Save first')
})

test('nothing to show renders nothing', () => {
  const { container } = render(<ProblemBars slug="s" line={line(1)} disabled={false} onAutofix={() => {}} onChanged={() => {}} />)
  expect(container).toBeEmptyDOMElement()
})

test.each([['route_review', 'Read-through'], ['rereview', 'Re-review'], ['autofix', 'Auto-fix'], ['spot-check', 'Spot-check'], [undefined, 'Flag']])(
  'a flag of %s is headed %s', (stage, label) => {
    render(<ProblemBars slug="s" line={line(1, { flags: [{ stage, note: 'Check the name' }] })} disabled={false} onAutofix={() => {}} onChanged={() => {}} />)
    expect(screen.getByRole('listitem')).toHaveTextContent(`${label}Check the name`)
  })
