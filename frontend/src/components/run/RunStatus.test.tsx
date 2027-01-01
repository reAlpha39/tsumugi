import { render, screen } from '@testing-library/react'
import { RunStatus } from './RunStatus'
import { pipelineJudgeCounts } from '../common/judgeCounts'
import { job } from '../../test/factories'
import type { JobStage } from '../../types'

const stage = (key: string, label: string, state: JobStage['state'], done: number | null, total: number | null): JobStage => ({
  key,
  label,
  state,
  done,
  total,
})
const stages = (reviewState: JobStage['state'] = 'current') => [
  stage('draft', 'Draft', 'done', 10, 10),
  stage('qc', 'QC', 'done', 10, null),
  stage('review', 'Review', reviewState, 4, 10),
  stage('fluency', 'Fluency', 'waiting', null, null),
]

test('shows the current stage, its place and its count while running', () => {
  render(<RunStatus job={job({ status: 'running', stages: stages() })} />)
  expect(screen.getByRole('region', { name: 'Run status' })).toBeInTheDocument()
  expect(screen.getByText('Review')).toHaveClass('text-indigo', 'font-medium')
  expect(screen.getByText('stage 3 of 4')).toBeInTheDocument()
  expect(screen.getByText('4 of 10')).toBeInTheDocument()
  const bar = screen.getByRole('progressbar', { name: 'Review' })
  expect(bar).toHaveAttribute('aria-valuenow', '4')
  expect(bar).toHaveAttribute('aria-valuemax', '10')
  expect(bar.firstElementChild).toHaveClass('bg-indigo-solid')
})

test('a finished run says every stage is done', () => {
  const done = stages('done').map((s) => ({ ...s, state: 'done' as const }))
  render(
    <RunStatus
      job={job({ status: 'done', stages: done, files: [{ path: 'a.ks', total: 1200, processed: 1200 }, { path: 'b.ks', total: 300, processed: 300 }] })}
    />,
  )
  expect(screen.getByText('All 4 stages done')).toBeInTheDocument()
  expect(screen.getByLabelText('done')).toBeInTheDocument()
  expect(screen.getByText('1,500 lines')).toBeInTheDocument()
})

test('a finished run does not count a skipped stage as done', () => {
  const done = [...stages('done').map((s) => ({ ...s, state: 'done' as const })), stage('route_review', 'Read-through', 'skipped', 0, 67)]
  render(<RunStatus job={job({ status: 'done', stages: done })} />)
  expect(screen.getByText('All 4 stages done')).toBeInTheDocument()
})

test('a finished run of one line says 1 line', () => {
  const done = stages('done').map((s) => ({ ...s, state: 'done' as const }))
  render(<RunStatus job={job({ status: 'done', stages: done, files: [{ path: 'a.ks', total: 1, processed: 1 }] })} />)
  expect(screen.getByText('1 line')).toBeInTheDocument()
})

test('a stopped run shows the stage it stopped in without a check', () => {
  render(<RunStatus job={job({ status: 'cancelled', finished_at: '2026-11-24T10:00:00Z', stages: stages() })} />)
  expect(screen.getByText('Review')).toHaveClass('text-ink')
  expect(screen.getByText('stage 3 of 4')).toBeInTheDocument()
  expect(screen.queryByLabelText('done')).toBeNull()
  expect(screen.getByRole('progressbar', { name: 'Review' }).firstElementChild).toHaveClass('bg-step')
})

test('a job without stages shows Draft with its line counts', () => {
  render(
    <RunStatus
      job={job({
        status: 'running',
        stats: { lines_processed: 1420, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null },
        files: [{ path: 'a.ks', total: 3580, processed: 1420 }],
      })}
    />,
  )
  expect(screen.getByText('Draft')).toBeInTheDocument()
  expect(screen.getByText('1,420 of 3,580')).toBeInTheDocument()
})

test('no job renders nothing', () => {
  const { container } = render(<RunStatus job={null} />)
  expect(container).toBeEmptyDOMElement()
})

test('the judge count shows under the bar, the fallback count does not', () => {
  const summary = { fallback: { answered: 8, blocked: 0, failed: 1 }, judge: { asked: 3, added: 1 } }
  render(<RunStatus job={job({ status: 'running', stages: stages(), summary })} />)
  expect(screen.queryByText(/fallback/)).toBeNull()
  expect(screen.getByText(pipelineJudgeCounts(summary)!)).toHaveClass('text-indigo', 'text-meta')
})

test('during a Draft batch wait the bar follows the batch count', () => {
  const draft = [stage('draft', 'Draft', 'current', 0, 100), stage('qc', 'QC', 'waiting', null, null)]
  const summary = { stage: 'draft', batch: [{ id: 'b1', chunks: [0, 9], status: 'in_progress', done: 412, total: 980 }] }
  render(<RunStatus job={job({ status: 'running', stages: draft, summary })} />)
  expect(screen.getByText('waiting for batch, 412 of 980')).toBeInTheDocument()
  const bar = screen.getByRole('progressbar', { name: 'Draft' })
  expect(bar).toHaveAttribute('aria-valuenow', '412')
  expect(bar).toHaveAttribute('aria-valuemax', '980')
})
