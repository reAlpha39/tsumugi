import { render, screen } from '@testing-library/react'
import { PipelineStrip } from './PipelineStrip'
import { job, project } from '../../test/factories'
import type { JobStage } from '../../types'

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

test('strip renders Draft, Review, QC, Auto-fix, Re-review items from a stages fixture with the right text, one highlighted', () => {
  const stages: JobStage[] = [
    { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
    { key: 'review', label: 'Review', state: 'current', done: 3, total: 10 },
    { key: 'qc', label: 'QC', state: 'waiting', done: 0, total: null },
    { key: 'autofix', label: 'Auto-fix', state: 'waiting', done: 0, total: 0 },
    { key: 'rereview', label: 'Re-review', state: 'waiting', done: null, total: 2 },
  ]
  const runningJob = job({ status: 'running', stages })
  render(<PipelineStrip job={runningJob} progress={null} />)

  const draft = screen.getByText('Draft 10 of 10')
  expect(draft).not.toHaveClass('bg-indigo-tint')
  expect(draft.querySelector('svg[aria-label="done"]')).toBeInTheDocument()

  const review = screen.getByText('Review 3 of 10')
  expect(review).toHaveClass('bg-indigo-tint', 'text-indigo')

  const qc = screen.getByText('QC 0 checked')
  expect(qc).not.toHaveClass('bg-indigo-tint')

  const autofix = screen.getByText('Auto-fix 0 of 0')
  expect(autofix).not.toHaveClass('bg-indigo-tint')

  const rereview = screen.getByText('Re-review 2 lines')
  expect(rereview).not.toHaveClass('bg-indigo-tint')
})

test('a done job shows checks and no highlight', () => {
  const stages: JobStage[] = [
    { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
    { key: 'review', label: 'Review', state: 'done', done: 10, total: 10 },
    { key: 'qc', label: 'QC', state: 'done', done: 10, total: null },
    { key: 'autofix', label: 'Auto-fix', state: 'done', done: 2, total: 2 },
    { key: 'rereview', label: 'Re-review', state: 'done', done: null, total: 2 },
  ]
  const doneJob = job({ status: 'done', stages })
  render(<PipelineStrip job={doneJob} progress={null} />)

  const checks = screen.getAllByLabelText('done')
  expect(checks).toHaveLength(5)

  for (const text of ['Draft 10 of 10', 'Review 10 of 10', 'QC 10 checked', 'Auto-fix 2 of 2', 'Re-review 2 lines']) {
    expect(screen.getByText(text)).not.toHaveClass('bg-indigo-tint')
  }
})

test('no Review item when stages lacks it (Review Focus 2)', () => {
  const stages: JobStage[] = [
    { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
    { key: 'qc', label: 'QC', state: 'waiting', done: 0, total: null },
    { key: 'autofix', label: 'Auto-fix', state: 'current', done: 1, total: 2 },
  ]
  const runningJob = job({ status: 'running', stages })
  render(<PipelineStrip job={runningJob} progress={null} />)

  expect(screen.getByText('Draft 10 of 10')).toBeInTheDocument()
  expect(screen.getByText('QC 0 checked')).toBeInTheDocument()
  expect(screen.getByText('Auto-fix 1 of 2')).toHaveClass('bg-indigo-tint')
  expect(screen.queryByText(/Review/)).toBeNull()
})

test('stages: [] keeps the old "Draft n of m" and QC text', () => {
  const oldJob = job({
    status: 'running',
    stats: stats(1420),
    files,
    stages: [],
  })
  render(<PipelineStrip job={oldJob} progress={null} />)
  expect(screen.getByText('Draft 1,420 of 3,580')).toHaveClass('bg-indigo-tint')
  expect(screen.getByText('QC 1,420 checked')).toBeInTheDocument()
})
