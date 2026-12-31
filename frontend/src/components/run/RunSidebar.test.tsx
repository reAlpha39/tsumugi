import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, it } from 'vitest'
import { job } from '../../test/factories'
import { RunSidebar } from './RunSidebar'

const rowLabels = () => Array.from(document.querySelectorAll('dt')).map((d) => d.textContent)

it('the Cost row sits right after Tokens', () => {
  const j = job({
    stats: {
      lines_processed: 1, accepted: 1, retries: 0, tokens_in: 1000, tokens_out: 500,
      avg_latency_ms: 2000, cost: 0.03, batch_cost: null, cost_partial: true,
    },
  })
  render(<MemoryRouter><RunSidebar job={j} progress={null} /></MemoryRouter>)
  const labels = rowLabels()
  expect(labels[labels.indexOf('Tokens') + 1]).toBe('Cost')
  expect(screen.getByText('Cost').nextElementSibling).toHaveTextContent('$0.03 + subs')
})

it('the Tokens row shows input, cached and output figures, and a dash when they are unknown', () => {
  const stats = { lines_processed: 1, accepted: 1, retries: 0, tokens_in: 886_400, tokens_out: 12_900, tokens_cached: 700_000, avg_latency_ms: null }
  const { rerender } = render(<MemoryRouter><RunSidebar job={job({ stats })} progress={null} /></MemoryRouter>)
  const cell = screen.getByText('Tokens').nextElementSibling
  expect(cell).toHaveTextContent(/886\.4k in ?700k cached ?12\.9k out/)
  rerender(<MemoryRouter><RunSidebar job={job()} progress={null} /></MemoryRouter>)
  expect(screen.getByText('Tokens').nextElementSibling).toHaveTextContent(/^–$/)
})

it('shows a dash for the cost with no run or no cost', () => {
  render(<MemoryRouter><RunSidebar job={job()} progress={null} /></MemoryRouter>)
  expect(screen.getByText('Cost').nextElementSibling).toHaveTextContent('–')
})

it('on a phone the column shows the stage list and scrolls as one', () => {
  const stages = [
    { key: 'draft', label: 'Draft', state: 'done' as const, done: 10, total: 10 },
    { key: 'review', label: 'Review', state: 'current' as const, done: 4, total: 10 },
  ]
  render(<MemoryRouter><RunSidebar job={job({ status: 'running', stages })} progress={null} /></MemoryRouter>)
  const list = screen.getByRole('region', { name: 'Stages' })
  expect(list).toHaveClass('hidden', 'max-[720px]:block')
  expect(list.closest('aside')).toHaveClass('max-[720px]:overflow-y-auto')
  expect(screen.getByRole('region', { name: 'Files' })).toHaveClass('max-[720px]:flex-none')
})

it('the fallback rows sit after Retries, one per reason that happened', () => {
  render(<MemoryRouter><RunSidebar job={job({ summary: { fallback: { answered: 8535, blocked: 0, failed: 1, quota: 8534 } } })} progress={null} /></MemoryRouter>)
  const labels = rowLabels()
  expect(labels.slice(labels.indexOf('Retries') + 1, labels.indexOf('Tokens'))).toEqual(['Fallback after quota', 'Fallback after a failure'])
  expect(screen.getByText('Fallback after quota').nextElementSibling).toHaveTextContent('8,534')
  expect(screen.getByText('Fallback after a failure').nextElementSibling).toHaveTextContent('1')
  expect(screen.queryByText('Fallback after a block')).toBeNull()
})

it('a run that never used the fallback shows no fallback row', () => {
  render(<MemoryRouter><RunSidebar job={job()} progress={null} /></MemoryRouter>)
  expect(rowLabels().some((l) => l?.startsWith('Fallback'))).toBe(false)
})

it('the Routes row comes first and names what the run took', () => {
  const summary = { scope_names: ['Aki', 'Scripts not in a route'] }
  render(<MemoryRouter><RunSidebar job={job({ summary })} progress={null} /></MemoryRouter>)
  expect(rowLabels()[0]).toBe('Routes')
  expect(screen.getByText('Routes').nextElementSibling).toHaveTextContent('Aki, Scripts not in a route')
})

it.each([
  ['no run', null],
  ['a run without the names', job()],
  ['names that are not a list', job({ summary: { scope_names: 'Aki' } })],
  ['a list that is not of strings', job({ summary: { scope_names: [1] } })],
])('there is no Routes row for %s', (_case, shown) => {
  render(<MemoryRouter><RunSidebar job={shown} progress={null} /></MemoryRouter>)
  expect(rowLabels()).not.toContain('Routes')
})
