import { render, screen, within } from '@testing-library/react'
import { overview } from '../../test/factories'
import type { OverviewProgress } from '../../types'
import { ProgressCard } from './ProgressCard'

const progress = (over: Partial<OverviewProgress> = {}): OverviewProgress => ({ ...overview().progress, ...over })

test('shows done of total, every legend count and bar widths that follow the counts', () => {
  const { container } = render(<ProgressCard progress={progress()} />)
  expect(screen.getByRole('heading', { level: 3, name: 'Progress' })).toBeInTheDocument()
  expect(screen.getByText('8 of 10 lines')).toBeInTheDocument()
  const legend = screen.getByRole('list')
  for (const [label, count] of [['Accepted', '5'], ['Approved', '2'], ['Edited', '1'], ['In Triage', '1'], ['Drafted', '1'], ['Untranslated', '0']]) {
    expect(within(legend).getByText(label).closest('li')).toHaveTextContent(`${label}${count}`)
  }
  const widths = [...container.querySelectorAll<HTMLElement>('[data-segment]')].map((el) => [el.dataset.segment, el.style.width])
  expect(widths).toEqual([
    ['accepted', '50%'], ['approved', '20%'], ['edited', '10%'], ['triage', '10%'], ['drafted', '10%'], ['untranslated', '0%'],
  ])
  expect(container.querySelector('[data-segment]')?.parentElement).toHaveAttribute('aria-hidden', 'true')
})

test('an empty project shows 0 of 0 lines and no NaN', () => {
  const empty = progress({ total: 0, done: 0, accepted: 0, approved: 0, edited: 0, triage: 0, drafted: 0, untranslated: 0 })
  const { container } = render(<ProgressCard progress={empty} />)
  expect(screen.getByText('0 of 0 lines')).toBeInTheDocument()
  expect(container.textContent).not.toMatch(/NaN/)
  for (const el of container.querySelectorAll<HTMLElement>('[data-segment]')) expect(el.style.width).toBe('0%')
})

test('widths are rounded, not long fractions', () => {
  const { container } = render(<ProgressCard progress={progress({ total: 3, accepted: 1, approved: 2, edited: 0, triage: 0, drafted: 0, untranslated: 0, done: 3 })} />)
  const widths = [...container.querySelectorAll<HTMLElement>('[data-segment]')].map((el) => el.style.width)
  expect(widths.slice(0, 2)).toEqual(['33.33%', '66.67%'])
})
