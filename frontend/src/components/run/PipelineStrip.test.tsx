import { render, screen } from '@testing-library/react'
import { PipelineStrip } from './PipelineStrip'
import { job, project } from '../../test/factories'
import type { JobOut, JobStage } from '../../types'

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

test('progress shows formatted accepted and in-triage totals', () => {
  const prog = project({ accepted: 1376, needs_you: 24 }).progress
  render(<PipelineStrip job={null} progress={prog} />)
  const accepted = screen.getByText('1,376 accepted')
  expect(accepted).toHaveClass('text-moss')
  const needsYou = screen.getByText('24 in triage')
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

test('Fluency sits between Review and QC with its own count, highlighted while current', () => {
  const stages: JobStage[] = [
    { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
    { key: 'review', label: 'Review', state: 'done', done: 10, total: 10 },
    { key: 'fluency', label: 'Fluency', state: 'current', done: 3, total: 10 },
    { key: 'qc', label: 'QC', state: 'waiting', done: 0, total: null },
  ]
  render(<PipelineStrip job={job({ status: 'running', stages })} progress={null} />)

  const fluency = screen.getByText('Fluency 3 of 10')
  expect(fluency).toHaveClass('bg-indigo-tint', 'text-indigo')
  const items = screen.getAllByText(/ of | checked/).map((el) => el.textContent)
  expect(items).toEqual(['Draft 10 of 10', 'Review 10 of 10', 'Fluency 3 of 10', 'QC 0 checked'])
})

test('Escalate comes last, after Re-review, with its own count, highlighted while current', () => {
  const stages: JobStage[] = [
    { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
    { key: 'qc', label: 'QC', state: 'waiting', done: 10, total: null },
    { key: 'autofix', label: 'Auto-fix', state: 'done', done: 2, total: 2 },
    { key: 'rereview', label: 'Re-review', state: 'done', done: null, total: 5 },
    { key: 'escalate', label: 'Escalate', state: 'current', done: 3, total: 5 },
  ]
  render(<PipelineStrip job={job({ status: 'running', stages })} progress={null} />)

  const escalate = screen.getByText('Escalate 3 of 5')
  expect(escalate).toHaveClass('bg-indigo-tint', 'text-indigo')
  expect(escalate.querySelector('svg[aria-label="done"]')).toBeNull()
  const rereview = screen.getByText('Re-review 5 lines')
  expect(rereview).not.toHaveClass('bg-indigo-tint')
  const items = screen.getAllByText(/ of | checked| lines/).map((el) => el.textContent)
  expect(items).toEqual(['Draft 10 of 10', 'QC 10 checked', 'Auto-fix 2 of 2', 'Re-review 5 lines', 'Escalate 3 of 5'])
})

test('a done job with an Escalate stage ticks it and highlights nothing', () => {
  const stages: JobStage[] = [
    { key: 'rereview', label: 'Re-review', state: 'done', done: null, total: 5 },
    { key: 'escalate', label: 'Escalate', state: 'done', done: 5, total: 5 },
  ]
  render(<PipelineStrip job={job({ status: 'done', stages })} progress={null} />)

  const escalate = screen.getByText('Escalate 5 of 5')
  expect(escalate.querySelector('svg[aria-label="done"]')).toBeInTheDocument()
  expect(escalate).not.toHaveClass('bg-indigo-tint')
})

test('a stopped job keeps its Escalate stage unticked and unhighlighted', () => {
  const stages: JobStage[] = [
    { key: 'rereview', label: 'Re-review', state: 'done', done: null, total: 5 },
    { key: 'escalate', label: 'Escalate', state: 'current', done: 1, total: 5 },
  ]
  render(<PipelineStrip job={job({ status: 'cancelled', finished_at: '2026-10-22T00:01:00Z', stages })} progress={null} />)

  const escalate = screen.getByText('Escalate 1 of 5')
  expect(escalate.querySelector('svg[aria-label="done"]')).toBeNull()
  expect(escalate).not.toHaveClass('bg-indigo-tint')
})

test('a done job with a Fluency stage ticks it and highlights nothing', () => {
  const stages: JobStage[] = [
    { key: 'fluency', label: 'Fluency', state: 'done', done: 10, total: 10 },
    { key: 'qc', label: 'QC', state: 'done', done: 10, total: null },
  ]
  render(<PipelineStrip job={job({ status: 'done', stages })} progress={null} />)

  const fluency = screen.getByText('Fluency 10 of 10')
  expect(fluency.querySelector('svg[aria-label="done"]')).toBeInTheDocument()
  expect(fluency).not.toHaveClass('bg-indigo-tint')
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

describe('ticks and highlight follow the stage state and the job status', () => {
  const ORDER: JobStage[] = [
    { key: 'draft', label: 'Draft', state: 'waiting', done: 10, total: 10 },
    { key: 'review', label: 'Review', state: 'waiting', done: 3, total: 10 },
    { key: 'qc', label: 'QC', state: 'waiting', done: 4, total: null },
    { key: 'autofix', label: 'Auto-fix', state: 'waiting', done: 0, total: 2 },
    { key: 'rereview', label: 'Re-review', state: 'waiting', done: null, total: 2 },
  ]
  const TEXTS = ['Draft 10 of 10', 'Review 3 of 10', 'QC 4 checked', 'Auto-fix 0 of 2', 'Re-review 2 lines']

  /** The backend's shape for a job that has not finished OK: stages before `current` done, then it, then the rest waiting. */
  const stoppedAt = (current: number): JobStage[] =>
    ORDER.map((stage, i) => ({ ...stage, state: i < current ? 'done' : i === current ? 'current' : 'waiting' }))
  /** The backend's shape for a done job: every stage done. */
  const allDone = (): JobStage[] => ORDER.map((stage) => ({ ...stage, state: 'done' }))

  const ticked = (text: string) => screen.getByText(text).querySelector('svg[aria-label="done"]') !== null
  const lit = (text: string) => screen.getByText(text).classList.contains('bg-indigo-tint')
  const marks = () => TEXTS.map((text) => ({ ticked: ticked(text), lit: lit(text) }))

  test.each(['running', 'queued'] as const)('%s: the current stage is highlighted, earlier ones ticked, later ones plain', (status) => {
    render(<PipelineStrip job={job({ status, stages: stoppedAt(1) })} progress={null} />)
    expect(marks()).toEqual([
      { ticked: true, lit: false },
      { ticked: false, lit: true },
      { ticked: false, lit: false },
      { ticked: false, lit: false },
      { ticked: false, lit: false },
    ])
  })

  test.each([
    ['paused', null],
    ['cancelled', null], // Stopping
    ['cancelled', '2026-10-22T00:01:00Z'],
    ['failed', '2026-10-22T00:01:00Z'],
  ] as const)('%s (finished_at %s): earlier stages ticked, the stopped stage neither ticked nor highlighted', (status, finished_at) => {
    render(<PipelineStrip job={job({ status, finished_at, stages: stoppedAt(2) })} progress={null} />)
    expect(marks()).toEqual([
      { ticked: true, lit: false },
      { ticked: true, lit: false },
      { ticked: false, lit: false },
      { ticked: false, lit: false },
      { ticked: false, lit: false },
    ])
  })

  test.each(['done', 'done_with_errors'] as const)('%s: every stage ticked, nothing highlighted', (status) => {
    render(<PipelineStrip job={job({ status, finished_at: '2026-10-22T00:05:00Z', stages: allDone() })} progress={null} />)
    expect(marks()).toEqual(TEXTS.map(() => ({ ticked: true, lit: false })))
  })
})

describe('an item with no count yet', () => {
  const textOf = (stage: JobStage) => {
    render(<PipelineStrip job={job({ status: 'running', stages: [stage] })} progress={null} />)
    return screen.getByText(/\S/).textContent
  }

  test.each([
    ['draft', 'Draft'],
    ['review', 'Review'],
    ['autofix', 'Auto-fix'],
  ] as const)('%s with a null total prints just its label, whatever done is', (key, label) => {
    expect(textOf({ key, label, state: 'waiting', done: null, total: null })).toBe(label)
  })

  test('a null total prints just the label even when done is a number', () => {
    expect(textOf({ key: 'review', label: 'Review', state: 'current', done: 3, total: null })).toBe('Review')
  })

  test.each([
    ['draft', 'Draft'],
    ['review', 'Review'],
    ['autofix', 'Auto-fix'],
  ] as const)('%s with a null done and a numeric total prints 0 of the total', (key, label) => {
    expect(textOf({ key, label, state: 'waiting', done: null, total: 5 })).toBe(`${label} 0 of 5`)
  })

  test('Re-review prints its line count only with a numeric total', () => {
    expect(textOf({ key: 'rereview', label: 'Re-review', state: 'waiting', done: null, total: 2 })).toBe('Re-review 2 lines')
  })

  test('Re-review with a null total prints just its label', () => {
    expect(textOf({ key: 'rereview', label: 'Re-review', state: 'waiting', done: null, total: null })).toBe('Re-review')
  })

  test('Re-review with a total of 0 prints 0 lines', () => {
    expect(textOf({ key: 'rereview', label: 'Re-review', state: 'waiting', done: null, total: 0 })).toBe('Re-review 0 lines')
  })

  test('Escalate prints its count like Auto-fix, and just its label with a null total', () => {
    expect(textOf({ key: 'escalate', label: 'Escalate', state: 'waiting', done: 3, total: 5 })).toBe('Escalate 3 of 5')
  })

  test('Escalate with a null total prints just its label', () => {
    expect(textOf({ key: 'escalate', label: 'Escalate', state: 'waiting', done: 0, total: null })).toBe('Escalate')
  })

  test('QC with a null done prints 0 checked', () => {
    expect(textOf({ key: 'qc', label: 'QC', state: 'waiting', done: null, total: null })).toBe('QC 0 checked')
  })
})

test('counts of a thousand or more get a thousands separator in every item', () => {
  const stages: JobStage[] = [
    { key: 'draft', label: 'Draft', state: 'waiting', done: 1234, total: 9999 },
    { key: 'review', label: 'Review', state: 'waiting', done: 1234, total: 9999 },
    { key: 'qc', label: 'QC', state: 'waiting', done: 1234, total: null },
    { key: 'autofix', label: 'Auto-fix', state: 'waiting', done: 1234, total: 9999 },
    { key: 'rereview', label: 'Re-review', state: 'waiting', done: null, total: 1234 },
  ]
  render(<PipelineStrip job={job({ status: 'running', stages })} progress={null} />)
  for (const text of [
    'Draft 1,234 of 9,999',
    'Review 1,234 of 9,999',
    'QC 1,234 checked',
    'Auto-fix 1,234 of 9,999',
    'Re-review 1,234 lines',
  ]) {
    expect(screen.getByText(text)).toBeInTheDocument()
  }
})

const batchJob = (batch: unknown, over: Partial<JobOut> = {}) =>
  job({
    status: 'running',
    stages: [
      { key: 'draft', label: 'Draft', state: 'current', done: 0, total: 980 },
      { key: 'qc', label: 'QC', state: 'waiting', done: 0, total: null },
    ],
    summary: { stage: 'draft', batch },
    ...over,
  })
const row = (over: Record<string, unknown> = {}) => ({ id: 'b1', chunks: [0, 9], status: 'in_progress', done: 412, total: 980, ...over })

test('strip reads "Draft · waiting for batch, 412 of 980" while a batch is out', () => {
  render(<PipelineStrip job={batchJob([row()])} progress={null} />)
  expect(screen.getByText('Draft · waiting for batch, 412 of 980')).toHaveClass('bg-indigo-tint')
  expect(screen.getByText('QC 0 checked')).toBeInTheDocument()
})

test('strip says "in progress" when a batch reports no count', () => {
  render(<PipelineStrip job={batchJob([row({ done: null, total: null })])} progress={null} />)
  expect(screen.getByText('Draft · waiting for batch, in progress')).toBeInTheDocument()
})

test('strip ignores a missing or malformed batch summary', () => {
  const { rerender } = render(<PipelineStrip job={batchJob(undefined)} progress={null} />)
  expect(screen.getByText('Draft 0 of 980')).toBeInTheDocument()
  rerender(<PipelineStrip job={batchJob({ id: 'b' })} progress={null} />)
  expect(screen.getByText('Draft 0 of 980')).toBeInTheDocument()
  rerender(<PipelineStrip job={batchJob([row({ status: 'completed' })])} progress={null} />)
  expect(screen.getByText('Draft 0 of 980')).toBeInTheDocument()
})

test('a job with summary.fallback shows the answered count and the blocked and failed split, with or without stages', () => {
  const summary = { fallback: { answered: 2, blocked: 1, failed: 1 } }
  const stages: JobStage[] = [{ key: 'draft', label: 'Draft', state: 'done', done: 3, total: 3 }]
  const { unmount } = render(<PipelineStrip job={job({ status: 'done', summary, stages })} progress={null} />)
  expect(screen.getByText('2 answered by fallback')).toHaveClass('text-indigo')
  expect(screen.getByText('(1 blocked, 1 failed)')).toBeInTheDocument()
  unmount()
  render(<PipelineStrip job={job({ status: 'done', summary })} progress={null} />)
  expect(screen.getByText('2 answered by fallback')).toBeInTheDocument()
  expect(screen.getByText('(1 blocked, 1 failed)')).toBeInTheDocument()
})

test('a job with no summary.fallback shows no fallback count', () => {
  render(<PipelineStrip job={job({ status: 'done', summary: { draft: { selected: 1 } } })} progress={null} />)
  expect(screen.queryByText(/answered by fallback/)).toBeNull()
  expect(screen.queryByText(/blocked,/)).toBeNull()
})

test('a job with summary.judge shows its counts, leaving out zero parts but asked', () => {
  const summary = { judge: { asked: 12, picked: 6, added: 5, made_flexible: 1, suggested: 2, flagged: 0, baseline: 4, failed: 0 } }
  render(<PipelineStrip job={job({ status: 'done', summary })} progress={null} />)
  expect(screen.getByText('Judge: 12 asked, 5 added, 1 made flexible, 4 baseline, 2 suggested')).toBeInTheDocument()
})

test('the judge line keeps asked at zero and lists flagged and failed last', () => {
  const summary = { judge: { asked: 0, picked: 0, added: 0, made_flexible: 0, suggested: 0, flagged: 0, baseline: 0, failed: 0 } }
  const { unmount } = render(<PipelineStrip job={job({ status: 'done', summary })} progress={null} />)
  expect(screen.getByText('Judge: 0 asked')).toBeInTheDocument()
  unmount()
  const busy = { judge: { asked: 3, picked: 0, added: 0, made_flexible: 0, suggested: 0, flagged: 2, baseline: 0, failed: 1 } }
  render(<PipelineStrip job={job({ status: 'done', summary: busy })} progress={null} />)
  expect(screen.getByText('Judge: 3 asked, 2 flagged, 1 failed')).toBeInTheDocument()
})

test('a pick of a form the entry already lists shows as used a listed form', () => {
  const summary = { judge: { asked: 5, picked: 3, added: 1, made_flexible: 0, suggested: 0, flagged: 0, baseline: 2, failed: 0 } }
  render(<PipelineStrip job={job({ status: 'done', summary })} progress={null} />)
  expect(screen.getByText('Judge: 5 asked, 1 added, 2 used a listed form, 2 baseline')).toBeInTheDocument()
})

test('a run without a judge shows no judge line', () => {
  render(<PipelineStrip job={job({ status: 'done', summary: { draft: { selected: 1 } } })} progress={null} />)
  expect(screen.queryByText(/Judge/)).not.toBeInTheDocument()
})

test('a malformed summary.judge shows no judge line', () => {
  render(<PipelineStrip job={job({ status: 'done', summary: { judge: 'nope' } })} progress={null} />)
  expect(screen.queryByText(/Judge/)).not.toBeInTheDocument()
})
