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
  expect(screen.getByText('Cost').nextElementSibling).toHaveTextContent('$0.03 + agy')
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
