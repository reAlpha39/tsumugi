import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { prepareJob, referenceState } from '../../test/factories'
import type { AuditJob, ReferenceState } from '../../types'
import { formatRun } from '../logs/format'
import { RunCards } from './RunCards'

const audit = (over: Partial<AuditJob> = {}) => prepareJob({ id: 9, summary: {}, ...over }) as AuditJob
const live = { status: 'running', finished_at: null } as const
const summary = {
  proposed: 35,
  step: { kind: 'batches' as const, runner: 'ref-runner', count: null },
}
const checked = { audit: { checked: 1086, accepted: 1, judged: 0, declined: 0, waiting: 0, sent_back: 0 } }

function cards(over: Partial<ReferenceState> | null) {
  render(
    <MemoryRouter>
      <RunCards slug="s" state={over && referenceState(over)} />
    </MemoryRouter>,
  )
}

const card = (title: string) => within(screen.getByRole('heading', { name: title }).closest('section')!)
const rows = (title: string) =>
  [...screen.getByRole('heading', { name: title }).closest('section')!.querySelectorAll('dt')].map((dt) => [dt.textContent, dt.nextElementSibling!.textContent])

test('before the state has loaded each card has its title and no rows', () => {
  cards(null)
  for (const title of ['Last Reference run', 'Last term audit']) {
    expect(rows(title)).toEqual([])
    expect(card(title).queryByText('Not run yet')).toBeNull()
    expect(screen.getByRole('heading', { name: title }).closest('section')!.querySelector('.shown-late')).not.toBeNull()
  }
})

test('before the first run a card says Not run yet and nothing else', () => {
  cards({})
  for (const title of ['Last Reference run', 'Last term audit']) {
    expect(card(title).getByText('Not run yet')).toBeInTheDocument()
    expect(rows(title)).toEqual([])
    expect(card(title).queryByRole('link')).toBeNull()
  }
})

test('a live run shows its batch and runner, and no bar, Logs or figure of 0', () => {
  cards({ job: prepareJob({ ...live, chunks_done: 3, chunks_total: 12, summary: { ...summary, proposed: 0 } }) })
  expect(screen.queryByRole('progressbar')).toBeNull()
  expect(rows('Reference run')).toEqual([['Batch', '3 of 12'], ['Runner', 'ref-runner']])
  expect(card('Reference run').queryByRole('link')).toBeNull()
  expect(screen.queryByText('Running')).toBeNull()
})

test('a live audit shows the batch and the runner', () => {
  cards({ audit_job: audit({ ...live, chunks_done: 1, chunks_total: 5, runner: { name: 'hy' } }) })
  expect(rows('Term audit')).toEqual([['Batch', '1 of 5'], ['Runner', 'hy']])
  expect(card('Term audit').queryByRole('link')).toBeNull()
})

test('a stopping run still counts as live', () => {
  cards({ job: prepareJob({ status: 'cancelled', finished_at: null }) })
  expect(screen.getByRole('heading', { name: 'Reference run' })).toBeInTheDocument()
  expect(card('Reference run').queryByRole('link')).toBeNull()
})

test('a finished run shows its runner, what it proposed and its own log', () => {
  cards({ job: prepareJob({ id: 7, summary, runner: { name: 'job-runner' } }) })
  expect(rows('Last Reference run')).toEqual([['Runner', 'job-runner'], ['Proposed', '35']])
  expect(card('Last Reference run').getByRole('link', { name: 'Logs' })).toHaveAttribute('href', '/p/s/logs?run=7')
  expect(card('Last Reference run').queryByText('Finished')).toBeNull()
})

test('a finished audit shows its start, runner, terms checked and its own log', () => {
  const job = audit({ summary: checked, runner: { name: 'hy' } })
  cards({ audit_job: job })
  expect(card('Last term audit').queryByText('Finished')).toBeNull()
  expect(rows('Last term audit')).toEqual([['Started', formatRun(job)], ['Runner', 'hy'], ['Terms checked', '1,086']])
  expect(card('Last term audit').getByRole('link', { name: 'Logs' })).toHaveAttribute('href', '/p/s/logs?run=9')
})

test('a stopped run and audit show the batch they stopped at', () => {
  const stopped = { status: 'cancelled', chunks_done: 3, chunks_total: 12 } as const
  cards({ job: prepareJob({ ...stopped, summary }), audit_job: audit(stopped) })
  expect(rows('Last Reference run')).toEqual([['Batch', '3 of 12'], ['Runner', 'ref-runner'], ['Proposed', '35']])
  expect(rows('Last term audit').slice(1)).toEqual([['Status', 'Stopped'], ['Batch', '3 of 12']])
})

test.each([
  { status: 'cancelled' },
  { status: 'cancelled', finished_at: null },
  { status: 'failed' },
  live,
])('an audit that is %o shows no terms checked', (over) => {
  cards({ audit_job: audit({ ...over, summary: checked }) })
  expect(screen.queryByText('Terms checked')).toBeNull()
})

test('an audit that finished with errors shows the terms checked', () => {
  cards({ audit_job: audit({ status: 'done_with_errors', summary: checked }) })
  expect(rows('Last term audit')).toContainEqual(['Terms checked', '1,086'])
})

test('a run stopped outside the batches names no batch and no step', () => {
  cards({ job: prepareJob({ status: 'cancelled', chunks_total: 0, summary: {} }) })
  expect(rows('Last Reference run')).toEqual([])
  expect(card('Last Reference run').queryByText('Not run yet')).toBeNull()
  expect(card('Last Reference run').getByRole('link', { name: 'Logs' })).toBeInTheDocument()
})

test.each([
  [{ status: 'done_with_errors', errors: 2 }, '2 batches failed'],
  [{ status: 'done_with_errors', errors: 1 }, '1 batch failed'],
  [{ status: 'failed', error: 'x'.repeat(200) }, 'x'.repeat(200)],
])('both cards say %o as their error in crimson', (over, text) => {
  cards({ job: prepareJob({ id: 4, ...over }), audit_job: audit(over) })
  for (const [title, id] of [['Last Reference run', 4], ['Last term audit', 9]] as const) {
    const error = card(title).getByText(text)
    const value = error.closest('dd')!
    expect(value).toHaveClass('text-crimson', 'wrap-anywhere')
    expect(value.previousElementSibling).toHaveTextContent('Error')
    // Wrapped, it reads from the left; a short one still stands at the right.
    expect(error).not.toBe(value)
    expect(error).toHaveClass('inline-block', 'text-left')
    expect(card(title).getByRole('link', { name: 'Logs' })).toHaveAttribute('href', `/p/s/logs?run=${id}`)
  }
})

test('during a live audit the Reference card shows its own pill and start', () => {
  const job = prepareJob({ summary: { proposed: 1 } })
  cards({ job, audit_job: audit(live) })
  expect(rows('Last Reference run')).toEqual([['Started', formatRun(job)], ['Proposed', '1']])
})

test('a live run keeps its own status and start while the audit is live too', () => {
  const job = prepareJob({ ...live, chunks_done: 3, chunks_total: 12, summary })
  cards({ job, audit_job: audit({ status: 'cancelled', finished_at: null }) })
  expect(rows('Reference run')).toEqual([['Started', formatRun(job)], ['Status', 'Running'], ['Batch', '3 of 12'], ['Runner', 'ref-runner'], ['Proposed so far', '35']])
})

test('an ended run names its own runner, a live one the runner of the step', () => {
  const judging = { runner: { name: 'job-runner' }, summary: { step: { kind: 'judge_terms' as const, runner: 'judge-runner', count: 4 } } }
  cards({ job: prepareJob(judging), audit_job: audit({ ...live, ...judging }) })
  expect(rows('Last Reference run')).toContainEqual(['Runner', 'job-runner'])
  expect(rows('Term audit')).toContainEqual(['Runner', 'judge-runner'])
})

test('the start wraps only after its comma', () => {
  const job = audit()
  cards({ audit_job: job })
  const value = card('Last term audit').getByText('Started').nextElementSibling!
  expect(value.textContent).toBe(formatRun(job))
  expect([...value.querySelectorAll('.whitespace-nowrap')].map((part) => part.textContent)).toEqual(formatRun(job).split(', '))
})

test('a job with an empty summary and no runner has neither row', () => {
  cards({ job: prepareJob({ summary: {} }), audit_job: audit() })
  expect(rows('Last Reference run')).toEqual([])
  expect(rows('Last term audit').map(([label]) => label)).toEqual(['Started'])
  expect(document.body.textContent).not.toContain('undefined')
})

const judge = { asked: 48, accepted: 30, edited: 7, flagged: 4, failed: 7 }

test('a finished run shows what it proposed and what the Judge did', () => {
  cards({ job: prepareJob({ runner: { name: 'job-runner' }, summary: { proposed: 35, judge, style_judge: { asked: 9, accepted: 9 } } }) })
  expect(rows('Last Reference run')).toEqual([
    ['Runner', 'job-runner'], ['Proposed', '35'], ['Judged', '48'], ['Accepted by the Judge', '37'], ['Flagged by the Judge', '4']])
})

test('a live run shows the Judge figures as soon as the tally has them', () => {
  cards({ job: prepareJob({ ...live, summary: { proposed: 35, judge: { asked: 12, accepted: 2 } } }) })
  expect(rows('Reference run').slice(1)).toEqual([['Proposed so far', '35'], ['Judged', '12'], ['Accepted by the Judge', '2']])
})

test('Judged is left out when it equals Proposed, and so is a figure of 0 or none', () => {
  cards({ job: prepareJob({ summary: { proposed: 48, judge: { asked: 48, edited: 3, flagged: 0 } } }) })
  expect(rows('Last Reference run')).toEqual([['Proposed', '48'], ['Accepted by the Judge', '3']])
})

test.each([
  [{ status: 'paused', finished_at: null }, 'Reference run', 'Paused'],
  [{ status: 'cancelled', finished_at: null }, 'Reference run', 'Stopping'],
  [{ status: 'failed' }, 'Last Reference run', 'Failed'],
  [{ status: 'done_with_errors' }, 'Last Reference run', 'Finished with errors'],
])('the status of %o has its row where the pill shows the audit', (over, title, word) => {
  cards({ job: prepareJob(over), audit_job: audit(live) })
  expect(rows(title)[1]).toEqual(['Status', word])
  expect(card(title).queryByText('Error')).toBeNull()
})
