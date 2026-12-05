import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { TimelineItem } from './TimelineItem'

const show = (props: Partial<Parameters<typeof TimelineItem>[0]> = {}) =>
  render(
    <ol>
      <TimelineItem tone="indigo" title="Drafted" meta="Draft, 2 min ago" {...props}>
        <p>The body</p>
      </TimelineItem>
    </ol>,
  )

test('each tone colours the dot outline on a surface fill', () => {
  for (const [tone, cls] of [['indigo', 'border-indigo-solid'], ['moss', 'border-moss'], ['crimson', 'border-crimson'], ['ochre', 'border-ochre'], ['muted', 'border-muted']] as const) {
    const { unmount } = show({ tone })
    expect(screen.getByTestId('history-dot')).toHaveClass(cls, 'bg-surface')
    unmount()
  }
})

test('the current item has a filled dot and a Current pill', () => {
  show({ current: true })
  expect(screen.getByTestId('history-dot')).toHaveClass('bg-indigo-solid')
  expect(screen.getByTestId('history-dot')).not.toHaveClass('bg-surface')
  expect(screen.getByText('Current')).toBeInTheDocument()
})

test('the line to the next dot is drawn on every item but the last', () => {
  show()
  expect(screen.getByRole('listitem')).toHaveClass('relative', 'before:bg-rule', 'last:before:hidden')
})

test('added and removed counts show only when not zero', () => {
  const { unmount } = show({ added: 2, removed: 1 })
  expect(screen.getByText('+2')).toHaveClass('text-moss')
  expect(screen.getByText('−1')).toHaveClass('text-crimson')
  unmount()
  show({ added: 0, removed: 0 })
  expect(screen.queryByText(/^[+−]/)).toBeNull()
})

test('with a toggle, the title is a button and the body shows only when open', async () => {
  const onToggle = vi.fn()
  const { rerender } = show({ open: false, onToggle, tag: '#12' })
  const title = screen.getByRole('button', { name: /Drafted/ })
  expect(title).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByText('#12')).toBeInTheDocument()
  expect(screen.queryByText('The body')).toBeNull()
  await userEvent.click(title)
  expect(onToggle).toHaveBeenCalledOnce()
  rerender(
    <ol>
      <TimelineItem tone="indigo" title="Drafted" meta="Draft, 2 min ago" open onToggle={onToggle}>
        <p>The body</p>
      </TimelineItem>
    </ol>,
  )
  expect(screen.getByRole('button', { name: /Drafted/ })).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByText('The body')).toBeInTheDocument()
})

test('without a toggle, the title is plain text, there is no chevron, and the body always shows', () => {
  show()
  expect(screen.queryByRole('button')).toBeNull()
  expect(screen.getByRole('listitem').querySelector('svg')).toBeNull()
  expect(screen.getByText('Drafted')).toBeInTheDocument()
  expect(screen.getByText('Draft, 2 min ago')).toBeInTheDocument()
  expect(screen.getByText('The body')).toBeInTheDocument()
})
