import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { SegmentBar, type Segment } from './SegmentBar'

const segments: Segment[] = [
  { key: 'accepted', label: 'Accepted', color: 'bg-moss', count: 2500 },
  { key: 'triage', label: 'In Triage', color: 'bg-ochre', count: 1, to: '/p/s/triage' },
]
const show = (items: Segment[], total: number) =>
  render(
    <MemoryRouter>
      <SegmentBar segments={items} total={total} />
    </MemoryRouter>,
  )
const widths = (container: HTMLElement) => [...container.querySelectorAll<HTMLElement>('[data-segment]')].map((el) => el.style.width)

test('widths follow the counts and the legend carries them as text', () => {
  const { container } = show(segments, 5000)
  expect(widths(container)).toEqual(['50%', '0.02%'])
  expect(screen.getByText('Accepted').closest('li')).toHaveTextContent('Accepted2,500')
  expect(screen.getByRole('link', { name: 'In Triage' })).toHaveAttribute('href', '/p/s/triage')
  expect(screen.queryByRole('link', { name: 'Accepted' })).toBeNull()
})

test('a total of 0 gives 0% and no NaN', () => {
  const { container } = show(segments.map((s) => ({ ...s, count: 0 })), 0)
  expect(widths(container)).toEqual(['0%', '0%'])
  expect(container.innerHTML).not.toMatch(/NaN/)
})
