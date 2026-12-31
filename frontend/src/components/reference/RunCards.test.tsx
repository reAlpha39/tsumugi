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

test('a live run shows the bar, the batch, the runner and what is proposed so far', () => {
  cards({ job: prepareJob({ ...live, chunks_done: 3, chunks_total: 12, summary: { ...summary, proposed: 0 } }) })
  const bar = card('Reference run').getByRole('progressbar')
  expect(bar).toHaveAttribute('aria-valuenow', '3')
  expect(bar).toHaveAttribute('aria-valuemax', '12')
  expect(rows('Reference run')).toEqual([['Batch', '3 of 12'], ['Runner', 'ref-runner'], ['Proposed so far', '0']])
  expect(card('Reference run').queryByRole('link')).toBeNull()
  expect(screen.queryByText('Running')).toBeNull()
})

test('a live audit shows the bar, the batch and the runner', () => {
  cards({ audit_job: audit({ ...live, chunks_done: 1, chunks_total: 5, runner: { name: 'hy' } }) })
  const bar = card('Term audit').getByRole('progressbar')
  expect(bar).toHaveAttribute('aria-valuenow', '1')
  expect(bar).toHaveAttribute('aria-valuemax', '5')
  expect(rows('Term audit')).toEqual([['Batch', '1 of 5'], ['Runner', 'hy']])
  expect(card('Term audit').queryByRole('link')).toBeNull()
})

test('a stopping run still counts as live', () => {
  cards({ job: prepareJob({ status: 'cancelled', finished_at: null }) })
  expect(card('Reference run').getByRole('progressbar')).toBeInTheDocument()
})

test('a finished run shows its runner, what it proposed and its own log', () => {
  cards({ job: prepareJob({ id: 7, summary, runner: { name: 'job-runner' } }) })
  expect(rows('Last Reference run')).toEqual([['Runner', 'job-runner'], ['Proposed', '35']])
  expect(card('Last Reference run').getByRole('link', { name: 'Logs' })).toHaveAttribute('href', '/p/s/logs?run=7')
  expect(card('Last Reference run').queryByRole('progressbar')).toBeNull()
  expect(card('Last Reference run').queryByText('Finished')).toBeNull()
})

test('a finished audit shows its state, start, runner, terms checked and its own log', () => {
  const job = audit({ summary: checked, runner: { name: 'hy' } })
  cards({ audit_job: job })
  expect(card('Last term audit').getByText('Finished')).toBeInTheDocument()
  expect(rows('Last term audit')).toEqual([['Started', formatRun(job)], ['Runner', 'hy'], ['Terms checked', '1,086']])
  expect(card('Last term audit').getByRole('link', { name: 'Logs' })).toHaveAttribute('href', '/p/s/logs?run=9')
})

test('a stopped run and audit show the batch they stopped at', () => {
  const stopped = { status: 'cancelled', chunks_done: 3, chunks_total: 12 } as const
  cards({ job: prepareJob({ ...stopped, summary }), audit_job: audit(stopped) })
  expect(rows('Last Reference run')).toEqual([['Batch', '3 of 12'], ['Runner', 'ref-runner'], ['Proposed', '35']])
  expect(rows('Last term audit').map(([label]) => label)).toEqual(['Started', 'Batch'])
  expect(card('Last term audit').getByText('Stopped')).toBeInTheDocument()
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
})

test.each([
  [{ status: 'done_with_errors', errors: 2 }, '2 batches failed'],
  [{ status: 'done_with_errors', errors: 1 }, '1 batch failed'],
  [{ status: 'failed', error: 'x'.repeat(200) }, 'x'.repeat(200)],
])('both cards say %o in crimson above their Logs link', (over, text) => {
  cards({ job: prepareJob({ id: 4, ...over }), audit_job: audit(over) })
  for (const [title, id] of [['Last Reference run', 4], ['Last term audit', 9]] as const) {
    const error = card(title).getByText(text)
    expect(error).toHaveClass('text-crimson', 'wrap-anywhere')
    const link = card(title).getByRole('link', { name: 'Logs' })
    expect(link).toHaveAttribute('href', `/p/s/logs?run=${id}`)
    expect(error.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  }
})

test('during a live audit the Reference card shows its own pill and start', () => {
  const job = prepareJob({ summary: { proposed: 1 } })
  cards({ job, audit_job: audit(live) })
  expect(card('Last Reference run').getByText('Finished')).toBeInTheDocument()
  expect(rows('Last Reference run')).toEqual([['Started', formatRun(job)], ['Proposed', '1']])
})

test('a live run keeps its own pill while the audit is live too', () => {
  const job = prepareJob({ ...live, chunks_done: 3, chunks_total: 12, summary })
  cards({ job, audit_job: audit({ status: 'cancelled', finished_at: null }) })
  expect(card('Reference run').getByText('Running')).toBeInTheDocument()
  expect(rows('Reference run').map(([label]) => label)).toEqual(['Started', 'Batch', 'Runner', 'Proposed so far'])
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
