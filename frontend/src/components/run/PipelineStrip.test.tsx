import { render, screen } from '@testing-library/react'
import { PipelineStrip } from './PipelineStrip'
import { job, project } from '../../test/factories'

const stats = (n: number) => ({
  lines_processed: n,
  accepted: 0,
  retries: 0,
  tokens_in: null,
  tokens_out: null,
  avg_latency_ms: null,
})
const files = [{ path: 'a.ks', total: 3580, processed: 1420 }]

test('running job highlights draft stage with indigo tint', () => {
  const runningJob = job({
    status: 'running',
    stats: stats(1420),
    files,
  })
  render(<PipelineStrip job={runningJob} progress={null} />)
  const draft = screen.getByText('Draft 1,420 of 3,580')
  expect(draft).toHaveClass('bg-indigo-tint', 'text-indigo')
  const qc = screen.getByText('QC 1,420 checked')
  expect(qc).not.toHaveClass('bg-indigo-tint')
})

test('null job shows Draft 0 of 0 without tint', () => {
  render(<PipelineStrip job={null} progress={null} />)
  const draft = screen.getByText('Draft 0 of 0')
  expect(draft).not.toHaveClass('bg-indigo-tint')
})

test('done job shows Draft text without tint and has done label', () => {
  const doneJob = job({
    status: 'done',
    stats: stats(1420),
    files,
  })
  render(<PipelineStrip job={doneJob} progress={null} />)
  const draft = screen.getByText('Draft 1,420 of 3,580')
  expect(draft).not.toHaveClass('bg-indigo-tint')
  expect(screen.getByLabelText('done')).toBeInTheDocument()
})

test('progress shows formatted accepted and need you totals', () => {
  const prog = project({ accepted: 1376, needs_you: 24 }).progress
  render(<PipelineStrip job={null} progress={prog} />)
  const accepted = screen.getByText('1,376 accepted')
  expect(accepted).toHaveClass('text-moss')
  const needsYou = screen.getByText('24 need you')
  expect(needsYou).toHaveClass('text-ochre-ink')
})
