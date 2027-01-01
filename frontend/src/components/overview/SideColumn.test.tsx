import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { formatStarted } from '../logs/format'
import type { OverviewData, OverviewRun, UsageRow, UsageTotals, WaitingItem } from '../../types'
import { SideColumn } from './SideColumn'

const run = (over: Partial<OverviewRun> = {}): OverviewRun => ({
  id: 12,
  status: 'done',
  pausing: false,
  created_at: '2026-10-30T09:59:00Z',
  started_at: '2026-10-30T10:00:00Z',
  finished_at: '2026-10-30T10:02:05Z',
  lines: 1_240,
  tokens_in: 12_500,
  tokens_out: 3_400,
  ...over,
})
const totals = (over: Partial<UsageTotals> = {}): UsageTotals => ({
  runs: 1_003,
  run_seconds: 125,
  tokens_in: 12_500,
  tokens_out: 3_400,
  cost: 2.19,
  cost_complete: true,
  ...over,
})
const row = (over: Partial<UsageRow> = {}): UsageRow => ({
  id: 'runner:index:api',
  label: 'index',
  detail: null,
  kind: 'api',
  stages: ['draft'],
  calls: 42,
  tokens_in: 9_000,
  tokens_out: 2_100,
  cost: 1.2,
  cost_label: null,
  ...over,
})
const overview = (over: Partial<OverviewData> = {}): OverviewData => ({
  usage: { totals: totals(), rows: [row()] },
  waiting: [],
  last_run: run(),
  files: [],
  routes: [],
  ...over,
})
const renderColumn = (data: OverviewData | null) =>
  render(
    <MemoryRouter>
      <SideColumn slug="s" data={data} />
    </MemoryRouter>,
  )
// Usage has a list under its rows, so its card and its list are two regions of one name: the card is first.
const card = (name: string) => within(screen.getAllByRole('region', { name })[0])
const pairs = (name: string) =>
  card(name)
    .queryAllByRole('term')
    .map((term) => [term.textContent, term.nextElementSibling?.textContent])
const usage = (rows: UsageRow[], t = totals()) => overview({ usage: { totals: t, rows } })
const rowOf = (name: string) => screen.getByTitle(name).closest('li') as HTMLElement
const waiting = (items: WaitingItem[]) => overview({ waiting: items })

test('a row per waiting item with its number and a link to its page', () => {
  renderColumn(
    waiting([
      { kind: 'triage', count: 1_026, reason: null },
      { kind: 'reference', count: 12, reason: null },
      { kind: 'spot_check', count: 1, reason: null },
      { kind: 'patch', count: null, reason: 'not_built' },
    ]),
  )
  expect(pairs('Waiting for you')).toEqual([
    ['Triage', '1,026'],
    ['Reference', '12'],
    ['Spot-check', '1'],
    ['Patch', 'Not built'],
  ])
  const links = card('Waiting for you').getAllByRole('link')
  expect(links.map((l) => l.getAttribute('href'))).toEqual(['/p/s/triage', '/p/s/reference', '/p/s/spot-check', '/p/s/patch'])
  expect(screen.getByText('1,026')).toHaveClass('text-ochre-ink')
  expect(screen.getByText('Not built')).not.toHaveClass('text-ochre-ink')
})

test('a stale patch reads Out of date', () => {
  renderColumn(waiting([{ kind: 'patch', count: null, reason: 'stale' }]))
  expect(pairs('Waiting for you')).toEqual([['Patch', 'Out of date']])
})

test('says nothing is waiting for an empty list', () => {
  renderColumn(waiting([]))
  expect(card('Waiting for you').getByText('Nothing is waiting for you.')).toBeInTheDocument()
  expect(card('Waiting for you').queryByRole('link')).not.toBeInTheDocument()
})

test('last run shows state, start, duration, lines and tokens, without number or links', () => {
  renderColumn(overview())
  expect(card('Last run').getByText('Finished')).toBeInTheDocument()
  expect(card('Last run').getAllByRole('term').map((t) => t.textContent)).toEqual(['Started', 'Took', 'Lines', 'Tokens'])
  const values = pairs('Last run').map(([, value]) => value)
  expect(values.slice(0, 3)).toEqual([formatStarted('2026-10-30T10:00:00Z'), '2 min 5 s', '1,240'])
  expect(card('Last run').getByTitle('Input tokens')).toHaveTextContent('12.5k in')
  expect(card('Last run').getByTitle('Output tokens')).toHaveTextContent('3.4k out')
  expect(card('Last run').queryByText(/12$|Run 12/)).not.toBeInTheDocument()
  expect(card('Last run').queryByRole('link')).not.toBeInTheDocument()
})

test('a live run has a dash for Took, and a dash for unknown tokens', () => {
  renderColumn(overview({ last_run: run({ status: 'running', finished_at: null, tokens_in: null, tokens_out: null }) }))
  expect(card('Last run').getByText('Running')).toBeInTheDocument()
  expect(pairs('Last run')[1]).toEqual(['Took', '–'])
  expect(pairs('Last run')[3]).toEqual(['Tokens', '–'])
})

test('a run that has just started has a dash for its lines and tokens, not zeros', () => {
  renderColumn(overview({ last_run: run({ status: 'running', finished_at: null, lines: 0, tokens_in: 0, tokens_out: 0 }) }))
  expect(pairs('Last run')[2]).toEqual(['Lines', '–'])
  expect(pairs('Last run')[3]).toEqual(['Tokens', '–'])
})

test('a run that never started has a dash for Took and its creation time as Started', () => {
  renderColumn(overview({ last_run: run({ status: 'cancelled', started_at: null }) }))
  expect(pairs('Last run')[0][1]).toBe(formatStarted('2026-10-30T09:59:00Z'))
  expect(pairs('Last run')[1]).toEqual(['Took', '–'])
})

test('a paused run whose last calls still run reads Pausing', () => {
  renderColumn(overview({ last_run: run({ status: 'paused', pausing: true, finished_at: null }) }))
  expect(card('Last run').getByText('Pausing')).toBeInTheDocument()
})

test('no run reads No runs yet', () => {
  renderColumn(overview({ last_run: null }))
  expect(card('Last run').getByText('No runs yet.')).toBeInTheDocument()
  expect(card('Last run').queryByRole('term')).not.toBeInTheDocument()
})

test('usage has the totals', () => {
  renderColumn(usage([row()]))
  expect(pairs('Usage').map(([label]) => label)).toEqual(['Total runs', 'Total time', 'Total tokens', 'Total cost'])
  expect(pairs('Usage')[0][1]).toBe('1,003')
  expect(pairs('Usage')[1][1]).toBe('2 min 5 s')
  expect(card('Usage').getAllByTitle('Input tokens')[0]).toHaveTextContent('12.5k in')
  expect(pairs('Usage')[3][1]).toBe('$2.19')
})

test('the total cost says reported while a runner reports none, and is left out when none does', () => {
  const partial = renderColumn(usage([row()], totals({ cost_complete: false })))
  expect(pairs('Usage')[3]).toEqual(['Total cost', '$2.19 reported'])
  partial.unmount()
  renderColumn(usage([row()], totals({ cost: null, cost_complete: false })))
  expect(pairs('Usage').map(([label]) => label)).toEqual(['Total runs', 'Total time', 'Total tokens'])
})

test('a total time under a second is left out, and shows from one second on', () => {
  const under = renderColumn(usage([row()], totals({ run_seconds: 0.4 })))
  expect(pairs('Usage').map(([label]) => label)).toEqual(['Total runs', 'Total tokens', 'Total cost'])
  under.unmount()
  renderColumn(usage([row()], totals({ run_seconds: 1 })))
  expect(pairs('Usage')[1]).toEqual(['Total time', '1 s'])
})

test.each([0, 0.004])('a cost of %s is not shown, in the total or in its row', (cost) => {
  renderColumn(usage([row({ cost })], totals({ cost, cost_complete: false })))
  expect(pairs('Usage').map(([label]) => label)).toEqual(['Total runs', 'Total time', 'Total tokens'])
  expect(card('Usage').queryByText(/\$|not reported|subscription/)).not.toBeInTheDocument()
})

test('a cost of half a cent is shown, in the total and in its row', () => {
  renderColumn(usage([row({ cost: 0.005 })], totals({ cost: 0.005 })))
  expect(pairs('Usage')[3]).toEqual(['Total cost', '$0.01'])
  expect(within(rowOf('index')).getByText('$0.01')).toBeInTheDocument()
})

test('a usage row has the runner, cost, stages and tokens, and no number of calls', () => {
  renderColumn(usage([row({ stages: ['draft', 'autofix'] })]))
  const first = within(rowOf('index'))
  expect(first.getByText('$1.20')).toBeInTheDocument()
  expect(first.getByText('Draft, Auto-fix')).toBeInTheDocument()
  expect(first.getByTitle('Input tokens')).toHaveTextContent('9k in')
  expect(first.getByTitle('Output tokens')).toHaveTextContent('2.1k out')
  expect(card('Usage').queryByText(/\bcalls?\b|\b42\b/)).not.toBeInTheDocument()
})

test('a row without a cost reads subscription or not reported, never a zero amount', () => {
  renderColumn(
    usage([
      row({ id: 'a', label: 'agy-low', kind: 'agy', cost: null, cost_label: 'subscription' }),
      row({ id: 'b', label: 'index', cost: null, cost_label: 'not_reported' }),
    ]),
  )
  expect(within(rowOf('agy-low')).getByText('subscription')).toBeInTheDocument()
  expect(within(rowOf('index')).getByText('not reported')).toBeInTheDocument()
  expect(card('Usage').queryByText(/\$0/)).not.toBeInTheDocument()
})

test('a row without stages shows its detail', () => {
  renderColumn(usage([row({ label: 'Scan', detail: 'gemini-flash', stages: [] })]))
  expect(within(rowOf('Scan')).getByText('gemini-flash')).toBeInTheDocument()
})

test('a row with neither stages nor detail has an empty note', () => {
  renderColumn(usage([row({ label: 'Assistant', detail: null, stages: [] })]))
  expect(rowOf('Assistant').querySelector('.text-meta > :first-child')).toHaveTextContent(/^$/)
})

test('a long runner name is cut and whole in its title', () => {
  const name = 'a-very-long-runner-name-'.repeat(3)
  renderColumn(usage([row({ label: name })]))
  expect(screen.getByTitle(name)).toHaveClass('truncate')
  expect(screen.getByTitle(name)).toHaveTextContent(name)
})

test('a project without usage has no totals and reads No usage yet', () => {
  renderColumn(usage([], totals({ runs: 0, run_seconds: 0, tokens_in: 0, tokens_out: 0, cost: null })))
  expect(card('Usage').queryByRole('term')).not.toBeInTheDocument()
  expect(card('Usage').getByText('No usage yet.')).toBeInTheDocument()
  expect(card('Usage').queryByRole('list')).not.toBeInTheDocument()
})

test('a total that is 0 is left out beside one that is not', () => {
  renderColumn(usage([], totals({ runs: 1, run_seconds: 0, tokens_in: 0, tokens_out: 0, cost: null })))
  expect(pairs('Usage')).toEqual([['Total runs', '1']])
  expect(card('Usage').getByText('No usage yet.')).toBeInTheDocument()
})

test('before the data the titles stand with no text, pill or rows', () => {
  renderColumn(null)
  expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['Waiting for you', 'Last run', 'Usage'])
  expect(screen.queryByText(/Nothing is waiting|No runs yet|No usage yet|Finished/)).not.toBeInTheDocument()
  expect(screen.queryByRole('term')).not.toBeInTheDocument()
  for (const name of ['Waiting for you', 'Last run', 'Usage']) {
    // The bars are hidden from screen readers, so there is no role to find them by.
    expect(screen.getAllByRole('region', { name })[0].querySelector('.shown-late')).toBeInTheDocument()
  }
  // Usage keeps its list region, so the card does not change its height when the data lands.
  expect(screen.getAllByRole('region', { name: 'Usage' })).toHaveLength(2)
})
