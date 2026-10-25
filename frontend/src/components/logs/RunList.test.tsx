import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { freezeNow, localIso } from '../../test/clock'
import { runItem } from '../../test/factories'
import { RunList } from './RunList'

describe('RunList', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('all five chips are shown with counts, even at 0', async () => {
    const runs = [
      runItem({ id: 5, status: 'running' }),
      runItem({ id: 4, status: 'done' }),
      runItem({ id: 3, status: 'done' }),
      runItem({ id: 2, status: 'done_with_errors', failed_chunks: 3 }),
      runItem({ id: 1, status: 'failed' }),
    ]
    const onFilter = vi.fn()

    render(
      <RunList
        runs={runs}
        filter="done"
        onFilter={onFilter}
        selectedId={4}
        onSelect={vi.fn()}
      />,
    )

    const group = screen.getByRole('group', { name: 'Filter by status' })
    const allBtn = within(group).getByRole('button', { name: 'All 5' })
    const doneBtn = within(group).getByRole('button', { name: 'Finished 2' })
    const errBtn = within(group).getByRole('button', { name: 'Had failures 1' })
    const stopBtn = within(group).getByRole('button', { name: 'Stopped 0' })
    const failBtn = within(group).getByRole('button', { name: 'Failed 1' })

    expect(allBtn).toHaveAttribute('aria-pressed', 'false')
    expect(doneBtn).toHaveAttribute('aria-pressed', 'true')
    expect(errBtn).toHaveAttribute('aria-pressed', 'false')
    expect(stopBtn).toHaveAttribute('aria-pressed', 'false')
    expect(failBtn).toHaveAttribute('aria-pressed', 'false')

    await userEvent.click(stopBtn)
    expect(onFilter).toHaveBeenCalledWith('cancelled')

    await userEvent.click(allBtn)
    expect(onFilter).toHaveBeenCalledWith('all')
  })

  it('the rows follow the filter and the footer counts them', () => {
    const runs = [
      runItem({ id: 5, status: 'running' }),
      runItem({ id: 4, status: 'done' }),
      runItem({ id: 3, status: 'done' }),
      runItem({ id: 2, status: 'done_with_errors', failed_chunks: 3 }),
      runItem({ id: 1, status: 'failed' }),
    ]

    const { rerender } = render(
      <RunList
        runs={runs}
        filter="done"
        onFilter={vi.fn()}
        selectedId={4}
        onSelect={vi.fn()}
      />,
    )

    const rowsDone = screen.getAllByRole('listitem')
    expect(rowsDone).toHaveLength(2)
    expect(screen.getByText('2 runs')).toBeInTheDocument()

    rerender(
      <RunList
        runs={runs}
        filter="cancelled"
        onFilter={vi.fn()}
        selectedId={null}
        onSelect={vi.fn()}
      />,
    )

    expect(screen.queryAllByRole('listitem')).toHaveLength(0)
    expect(screen.getByText('No runs with this status.')).toBeInTheDocument()
    expect(screen.getByText('0 runs')).toBeInTheDocument()

    rerender(
      <RunList
        runs={runs}
        filter="done_with_errors"
        onFilter={vi.fn()}
        selectedId={2}
        onSelect={vi.fn()}
      />,
    )

    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(screen.getByText('1 run')).toBeInTheDocument()
  })

  it('a row shows its pill, date, title and summary', () => {
    freezeNow()
    const runs = [
      runItem({
        id: 10,
        status: 'done_with_errors',
        failed_chunks: 7,
        started_at: localIso(9, 24, 12, 38),
        stage: 'draft',
        files: 1,
        lines: 3556,
        accepted: 3359,
        finished_at: null,
      }),
      runItem({ id: 11, status: 'running' }),
      runItem({ id: 12, status: 'paused' }),
      runItem({ id: 13, status: 'failed' }),
      runItem({ id: 14, status: 'cancelled', finished_at: '2026-10-22T00:00:26Z' }),
      runItem({ id: 15, status: 'done' }),
    ]

    render(
      <RunList
        runs={runs}
        filter="all"
        onFilter={vi.fn()}
        selectedId={10}
        onSelect={vi.fn()}
      />,
    )

    const items = screen.getAllByRole('listitem')
    const row10Btn = within(items[0]).getByRole('button')
    expect(row10Btn.textContent).toContain('7 chunks failed')
    expect(row10Btn.textContent).toContain('24 Oct 12:38')
    expect(row10Btn.textContent).toContain('Draft, 1 file')
    expect(row10Btn.textContent).toContain('3,556 lines, 3,359 accepted')

    const pill10 = within(items[0]).getByText('7 chunks failed')
    expect(pill10).toHaveClass('bg-ochre-tint')

    const pillRunning = within(items[1]).getByText('Running')
    expect(pillRunning).toHaveClass('bg-indigo-tint')

    const pillPaused = within(items[2]).getByText('Paused')
    expect(pillPaused).toHaveClass('bg-ochre-tint')

    const pillFailed = within(items[3]).getByText('Failed')
    expect(pillFailed).toHaveClass('bg-crimson-tint')

    const pillStopped = within(items[4]).getByText('Stopped')
    expect(pillStopped).toHaveClass('bg-paper')

    const pillFinished = within(items[5]).getByText('Finished')
    expect(pillFinished).toHaveClass('bg-moss-tint')
  })

  it('the selected row has the tint and the bar', async () => {
    const onSelect = vi.fn()
    const runs = [runItem({ id: 1 }), runItem({ id: 2 })]

    render(
      <RunList
        runs={runs}
        filter="all"
        onFilter={vi.fn()}
        selectedId={1}
        onSelect={onSelect}
      />,
    )

    const items = screen.getAllByRole('listitem')
    const btn1 = within(items[0]).getByRole('button')
    const btn2 = within(items[1]).getByRole('button')

    expect(btn1).toHaveAttribute('aria-current', 'true')
    expect(btn2).not.toHaveAttribute('aria-current')

    expect(items[0]).toHaveClass('bg-indigo-tint')
    expect(items[0]).toHaveClass('border-l-indigo-solid')
    expect(items[1]).toHaveClass('border-l-transparent')

    await userEvent.click(btn2)
    expect(onSelect).toHaveBeenCalledWith(2)
  })

  it('the selected row scrolls into view when selected', () => {
    const scrollIntoView = vi.fn()
    window.HTMLElement.prototype.scrollIntoView = scrollIntoView

    const runs = [runItem({ id: 1 }), runItem({ id: 2 })]
    const { rerender } = render(
      <RunList
        runs={runs}
        filter="all"
        onFilter={vi.fn()}
        selectedId={null}
        onSelect={vi.fn()}
      />,
    )

    expect(scrollIntoView).not.toHaveBeenCalled()

    rerender(
      <RunList
        runs={runs}
        filter="all"
        onFilter={vi.fn()}
        selectedId={2}
        onSelect={vi.fn()}
      />,
    )

    expect(scrollIntoView).toHaveBeenCalledWith({ block: 'nearest' })
  })

  it('the run list is one labelled scroll region', () => {
    const runs = [runItem({ id: 1 }), runItem({ id: 2 })]

    render(
      <RunList
        runs={runs}
        filter="all"
        onFilter={vi.fn()}
        selectedId={1}
        onSelect={vi.fn()}
      />,
    )

    const region = screen.getByRole('region', { name: 'Run list' })
    expect(region).toHaveAttribute('tabindex', '0')
    expect(within(region).getAllByRole('listitem')).toHaveLength(2)
    expect(within(region).queryByRole('group', { name: 'Filter by status' })).not.toBeInTheDocument()
    expect(within(region).queryByText('2 runs')).not.toBeInTheDocument()
  })

  it('note shows only when given', () => {
    const runs = [runItem({ id: 1 })]

    const { rerender } = render(
      <RunList
        runs={runs}
        filter="all"
        onFilter={vi.fn()}
        selectedId={1}
        onSelect={vi.fn()}
      />,
    )

    expect(screen.queryByText('Could not refresh the list.')).not.toBeInTheDocument()

    rerender(
      <RunList
        runs={runs}
        filter="all"
        onFilter={vi.fn()}
        selectedId={1}
        onSelect={vi.fn()}
        note="Could not refresh the list."
      />,
    )

    const noteEl = screen.getByText('Could not refresh the list.')
    expect(noteEl).toBeInTheDocument()
    expect(noteEl).toHaveClass('text-meta')
    expect(noteEl).toHaveClass('text-muted')
  })
})
