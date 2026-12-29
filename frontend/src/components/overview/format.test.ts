import type { UsageRow } from '../../types'
import { costText, rowCost, stagesText } from './format'

test.each([
  [3.41, true, '$3.41'],
  [3.41, false, '$3.41 reported'],
  [null, false, 'not reported'],
  [null, true, 'not reported'],
  [12.5, true, '$12.50'],
  [0, true, '$0.00'],
])('costText %j complete=%j reads %s', (cost, complete, text) => {
  expect(costText(cost, complete)).toBe(text)
})

const row = (over: Partial<UsageRow>): UsageRow => ({
  id: 'r',
  label: 'r',
  detail: null,
  kind: 'api',
  stages: [],
  calls: 1,
  tokens_in: 0,
  tokens_out: 0,
  cost: null,
  cost_label: null,
  ...over,
})

test('rowCost shows the amount, else subscription or not reported', () => {
  expect(rowCost(row({ cost: 0.5 }))).toBe('$0.50')
  expect(rowCost(row({ cost: null, cost_label: 'subscription' }))).toBe('subscription')
  expect(rowCost(row({ cost: null, cost_label: 'not_reported' }))).toBe('not reported')
  expect(rowCost(row({ cost: null, cost_label: null }))).toBe('not reported')
})

test('stagesText joins stage labels', () => {
  expect(stagesText(['draft', 'autofix', 'route_review', 'rereview'])).toBe('Draft, Auto-fix, Read-through, Re-review')
  expect(stagesText([])).toBe('')
})
