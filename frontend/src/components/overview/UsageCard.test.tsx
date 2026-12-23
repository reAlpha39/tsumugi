import { render, screen, within } from '@testing-library/react'
import type { UsageRow, UsageTotals } from '../../types'
import { UsageCard } from './UsageCard'

const totals = (over: Partial<UsageTotals> = {}): UsageTotals => ({
  runs: 3,
  run_seconds: 125,
  tokens_in: 12_500,
  tokens_out: 3_400,
  cost: 3.41,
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
const renderCard = (rows: UsageRow[], t = totals()) => render(<UsageCard usage={{ totals: t, rows }} />)
const totalsLine = () => screen.getByRole('heading', { name: 'Usage' }).nextElementSibling
const rowOf = (name: string) => screen.getByTitle(name).closest('li') as HTMLElement

test('rows show runner label, stages, calls, tokens and cost; the Earlier runs row shows a dash for unknown calls', () => {
  renderCard([
    row({ stages: ['draft', 'autofix'] }),
    row({ id: 'earlier', label: 'Earlier runs (runner not recorded)', kind: null, stages: [], calls: null, tokens_in: 100, tokens_out: 50, cost: null, cost_label: 'not_reported' }),
  ])
  expect(screen.getByRole('heading', { level: 3, name: 'Usage' })).toBeInTheDocument()
  const first = within(rowOf('index'))
  expect(first.getByText('Draft, Auto-fix')).toBeInTheDocument()
  expect(first.getByText('42 calls')).toBeInTheDocument()
  expect(first.getByTitle('Input tokens')).toHaveTextContent('9k in')
  expect(first.getByTitle('Output tokens')).toHaveTextContent('2.1k out')
  expect(first.getByText('$1.20')).toBeInTheDocument()
  const earlier = within(rowOf('Earlier runs (runner not recorded)'))
  expect(earlier.getByText('–')).toBeInTheDocument()
  expect(earlier.queryByText(/calls/)).not.toBeInTheDocument()
  expect(earlier.getByText('not reported')).toBeInTheDocument()
})

test('scan, speaker naming and assistant rows show their detail', () => {
  renderCard([
    row({ id: 'scan', label: 'Scan', detail: 'gemini-flash', stages: [] }),
    row({ id: 'naming', label: 'Speaker naming', detail: 'index, agy-low', stages: [] }),
    row({ id: 'assistant', label: 'Assistant', detail: null, stages: [] }),
  ])
  expect(within(rowOf('Scan')).getByText('gemini-flash')).toBeInTheDocument()
  expect(within(rowOf('Speaker naming')).getByText('index, agy-low')).toBeInTheDocument()
  expect(within(rowOf('Assistant')).queryByText(/index|gemini/)).not.toBeInTheDocument()
})

test('an agy row reads subscription and never a zero amount', () => {
  renderCard([row({ label: 'agy-low', kind: 'agy', cost: null, cost_label: 'subscription' })])
  expect(screen.getByText('subscription')).toBeInTheDocument()
  expect(screen.queryByText(/\$0/)).not.toBeInTheDocument()
})

test('an api row with no reported cost reads not reported', () => {
  renderCard([row({ cost: null, cost_label: 'not_reported' })], totals({ cost: null }))
  expect(within(rowOf('index')).getByText('not reported')).toBeInTheDocument()
})

test('a partly priced row shows its amount', () => {
  renderCard([row({ cost: 0.4, cost_label: null })], totals({ cost_complete: false }))
  expect(within(rowOf('index')).getByText('$0.40')).toBeInTheDocument()
})

test('the totals line is partial-aware and singular for one run', () => {
  const { unmount } = renderCard([row()])
  expect(totalsLine()).toHaveTextContent(/^3 runs, 2 min 5 s, 12\.5k in ?3\.4k out, \$3\.41$/)
  unmount()
  const again = renderCard([row()], totals({ runs: 1, cost_complete: false }))
  expect(totalsLine()).toHaveTextContent(/^1 run, 2 min 5 s, 12\.5k in ?3\.4k out, \$3\.41 reported$/)
  again.unmount()
  renderCard([row()], totals({ cost: null, cost_complete: false }))
  expect(totalsLine()).toHaveTextContent(/, not reported$/)
})

test('no rows reads No usage yet and the totals line reads 0 runs', () => {
  renderCard([], totals({ runs: 0, run_seconds: 0, tokens_in: 0, tokens_out: 0, cost: null, cost_complete: true }))
  expect(totalsLine()).toHaveTextContent(/^0 runs, 0 s, 0 in ?0 out$/)
  expect(screen.getByText('No usage yet.')).toBeInTheDocument()
  expect(screen.queryByRole('list')).not.toBeInTheDocument()
})

test('a very long runner name truncates and keeps its full text in the title', () => {
  const name = 'a-very-long-runner-name-'.repeat(8)
  renderCard([row({ label: name })])
  const label = screen.getByTitle(name)
  expect(label).toHaveClass('truncate')
  expect(label).toHaveTextContent(name)
  expect(label.parentElement).toHaveClass('min-w-0')
})

test('one call reads singular', () => {
  renderCard([row({ calls: 1 })])
  expect(within(rowOf('index')).getByText('1 call')).toBeInTheDocument()
})
