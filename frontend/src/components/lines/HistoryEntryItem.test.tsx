import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { historyEntry } from '../../test/factories'
import { exactTime } from '../common/relativeTime'
import { describeHistory } from './historyModel'
import { HistoryEntryItem } from './HistoryEntryItem'

describe('HistoryEntryItem', () => {
  it('the header is a button that reports its state', async () => {
    const view = describeHistory([historyEntry({ action: 'translated' })])[0]
    const onToggle = vi.fn()
    const { rerender } = render(
      <ol>
        <HistoryEntryItem view={view} open={false} onToggle={onToggle} />
      </ol>
    )

    const button = screen.getByRole('button', { name: /Translated/ })
    expect(button).toHaveAttribute('aria-expanded', 'false')

    rerender(
      <ol>
        <HistoryEntryItem view={view} open={true} onToggle={onToggle} />
      </ol>
    )
    expect(button).toHaveAttribute('aria-expanded', 'true')

    await userEvent.click(button)
    expect(onToggle).toHaveBeenCalledTimes(1)

    button.focus()
    await userEvent.keyboard('{Enter}')
    await userEvent.keyboard(' ')
    expect(onToggle).toHaveBeenCalledTimes(3)
  })

  it('wraps the header without fixing its height and keeps the id right-aligned', () => {
    const view = describeHistory([historyEntry({ id: '4521' })])[0]
    render(<ol><HistoryEntryItem view={view} open={false} onToggle={vi.fn()} /></ol>)

    const button = screen.getByRole('button', { name: /Translated/ })
    expect(button).toHaveClass('flex-wrap', 'min-h-[22px]')
    expect(button.className.split(/\s+/).some((name) => /^h-/.test(name))).toBe(false)
    expect(screen.getByText('#4521')).toHaveClass('ml-auto')
  })

  it('Current', () => {
    const singleView = describeHistory([historyEntry({ text: 'Hello' })])[0]
    const { rerender } = render(
      <ol>
        <HistoryEntryItem view={singleView} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const singleButton = screen.getByRole('button', { name: /Translated/ })
    expect(within(singleButton).getByText('Current')).toBeInTheDocument()

    const views = describeHistory([
      historyEntry({ action: 'kept', text: null }),
      historyEntry({ action: 'translated', text: 'A' }),
    ])
    rerender(
      <ol>
        <HistoryEntryItem view={views[0]} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const keptButton = screen.getByRole('button', { name: /Kept as is/ })
    expect(within(keptButton).getByText('Current')).toBeInTheDocument()
    rerender(
      <ol>
        <HistoryEntryItem view={views[1]} open={false} onToggle={vi.fn()} />
      </ol>
    )
    expect(within(screen.getByRole('button', { name: /Translated/ })).queryByText('Current')).not.toBeInTheDocument()
  })

  it('an open check that kept the text says so', () => {
    const [kept] = describeHistory([
      historyEntry({ action: 'kept', text: null, note: 'Faithful.' }),
      historyEntry({ action: 'translated', text: 'A' }),
    ])
    render(
      <ol>
        <HistoryEntryItem view={kept} open onToggle={vi.fn()} />
      </ol>
    )
    expect(screen.getByText('Faithful.')).toBeInTheDocument()
    expect(screen.getByText('No change to the text')).toBeInTheDocument()
  })

  it('stat', () => {
    const twoEdits = describeHistory([
      historyEntry({ text: 'Get out!' }),
      historyEntry({ text: 'Get back!' }),
    ])
    const { rerender } = render(
      <ol>
        <HistoryEntryItem view={twoEdits[0]} open={false} onToggle={vi.fn()} />
      </ol>
    )

    const button = screen.getByRole('button', { name: /Translated/ })
    const addedSpan = within(button).getByText('+1')
    expect(addedSpan).toHaveClass('text-moss')
    const removedSpan = within(button).getByText('−1')
    expect(removedSpan).toHaveClass('text-crimson')

    const firstThreeRows = describeHistory([
      historyEntry({ text: 'row 1\nrow 2\nrow 3' }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={firstThreeRows} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const buttonThree = screen.getByRole('button', { name: /Translated/ })
    expect(within(buttonThree).getByText('+3')).toHaveClass('text-moss')
    expect(within(buttonThree).queryByText(/−/)).not.toBeInTheDocument()

    const clearAfterTwoRows = describeHistory([
      historyEntry({ action: 'cleared', text: '' }),
      historyEntry({ text: 'a\nb' }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={clearAfterTwoRows} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const buttonClear = screen.getByRole('button', { name: /Cleared/ })
    expect(within(buttonClear).getByText('−2')).toHaveClass('text-crimson')
    expect(within(buttonClear).queryByText(/\+/)).not.toBeInTheDocument()

    const sameView = describeHistory([
      historyEntry({ text: 'Same' }),
      historyEntry({ text: 'Same' }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={sameView} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const buttonSame = screen.getByRole('button', { name: /Translated/ })
    expect(within(buttonSame).queryByText(/\+/)).not.toBeInTheDocument()
    expect(within(buttonSame).queryByText(/−/)).not.toBeInTheDocument()

    const keptView = describeHistory([
      historyEntry({ action: 'kept', text: null }),
      historyEntry({ text: 'A' }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={keptView} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const buttonKept = screen.getByRole('button', { name: /Kept as is/ })
    expect(within(buttonKept).queryByText(/\+/)).not.toBeInTheDocument()
    expect(within(buttonKept).queryByText(/−/)).not.toBeInTheDocument()

    const clearWithNothing = describeHistory([
      historyEntry({ action: 'cleared', text: '' }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={clearWithNothing} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const buttonEmptyClear = screen.getByRole('button', { name: /Cleared/ })
    expect(within(buttonEmptyClear).queryByText(/\+/)).not.toBeInTheDocument()
    expect(within(buttonEmptyClear).queryByText(/−/)).not.toBeInTheDocument()
  })

  it('the id is the only monospace', () => {
    const view = describeHistory([
      historyEntry({ id: '4521', text: 'Text' }),
    ])[0]
    const { container } = render(
      <ol>
        <HistoryEntryItem view={view} open={false} onToggle={vi.fn()} />
      </ol>
    )

    const idSpan = screen.getByText('#4521')
    expect(idSpan).toHaveClass('font-mono', 'text-muted', 'text-[11px]')
    expect(container.querySelectorAll('.font-mono')).toHaveLength(1)
  })

  it('the second line', () => {
    const now = Date.now()
    const twoDaysAgo = new Date(now - 2 * 86_400 * 1000).toISOString()
    const twoHoursAgo = new Date(now - 2 * 3_600 * 1000).toISOString()

    const viewDraft = describeHistory([
      historyEntry({
        stage: 'draft',
        author: 'agy-gemini',
        created_at: twoDaysAgo,
      }),
    ])[0]
    const { rerender } = render(
      <ol>
        <HistoryEntryItem view={viewDraft} open={false} onToggle={vi.fn()} />
      </ol>
    )

    const draftHeading = screen.getByText('Draft')
    expect(draftHeading.tagName).toBe('B')
    expect(draftHeading).toHaveClass('font-semibold', 'text-ink')
    const draftSecondLine = draftHeading.closest('p')
    expect(draftSecondLine).toHaveTextContent('Draft, agy-gemini, 2 days ago')
    const draftTime = draftSecondLine?.querySelector('time')
    expect(draftTime).toHaveAttribute('dateTime', twoDaysAgo)
    expect(draftTime).toHaveAttribute('title', exactTime(twoDaysAgo))

    const viewHuman = describeHistory([
      historyEntry({
        stage: 'human',
        author: 'human',
        created_at: twoHoursAgo,
      }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={viewHuman} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const humanHeading = screen.getByText('Human')
    const humanSecondLine = humanHeading.closest('p')
    expect(humanSecondLine).toHaveTextContent('Human, 2 hours ago')

    const viewQC = describeHistory([
      historyEntry({
        stage: 'qc',
        author: '',
        created_at: twoDaysAgo,
      }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={viewQC} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const qcHeading = screen.getByText('QC')
    const qcSecondLine = qcHeading.closest('p')
    expect(qcSecondLine).toHaveTextContent('QC, 2 days ago')
  })

  it('an entry from the fluency stage is headed Fluency with its author', () => {
    const view = describeHistory([historyEntry({ stage: 'fluency', action: 'rewrote', author: 'agy-gemini' })])[0]
    render(
      <ol>
        <HistoryEntryItem view={view} open={false} onToggle={vi.fn()} />
      </ol>
    )

    const heading = screen.getByText('Fluency')
    expect(heading.tagName).toBe('B')
    expect(heading.closest('p')).toHaveTextContent('Fluency, agy-gemini')
  })

  it('a kept entry from the escalate stage is headed Escalate with its author and note', () => {
    const view = describeHistory([
      historyEntry({ stage: 'escalate', action: 'kept', author: 'agy-gemini-high', note: 'Reads right with the scene around it.' }),
    ])[0]
    render(
      <ol>
        <HistoryEntryItem view={view} open={true} onToggle={vi.fn()} />
      </ol>
    )

    const heading = screen.getByText('Escalate')
    expect(heading.tagName).toBe('B')
    expect(heading.closest('p')).toHaveTextContent('Escalate, agy-gemini-high')
    expect(screen.getByText('Reads right with the scene around it.')).toBeInTheDocument()
  })

  it('the dot', () => {
    // Current is false when text is null or preceded by newer text
    const entries = describeHistory([
      historyEntry({ stage: 'draft', text: 'Newest' }), // isCurrent: true, tone: agent
      historyEntry({ stage: 'draft', author: 'agy', text: 'Older agent' }), // isCurrent: false, tone: agent
      historyEntry({ stage: 'human', author: 'human', text: 'Older human' }), // isCurrent: false, tone: human
      historyEntry({ stage: 'human', text: '' }), // isCurrent: false, tone: clear
    ])

    const { rerender } = render(
      <ol>
        <HistoryEntryItem view={entries[1]} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const agentDot = screen.getByTestId('history-dot')
    expect(agentDot).toHaveClass('border-indigo-solid', 'bg-surface')
    expect(agentDot).not.toHaveClass('bg-indigo-solid')

    const li = agentDot.closest('li')
    expect(li).toHaveClass('relative', 'last:before:hidden')

    rerender(
      <ol>
        <HistoryEntryItem view={entries[2]} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const humanDot = screen.getByTestId('history-dot')
    expect(humanDot).toHaveClass('border-moss', 'bg-surface')

    rerender(
      <ol>
        <HistoryEntryItem view={entries[3]} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const clearDot = screen.getByTestId('history-dot')
    expect(clearDot).toHaveClass('border-crimson', 'bg-surface')

    rerender(
      <ol>
        <HistoryEntryItem view={entries[0]} open={false} onToggle={vi.fn()} />
      </ol>
    )
    const currentDot = screen.getByTestId('history-dot')
    expect(currentDot).toHaveClass('bg-indigo-solid')
    expect(currentDot).not.toHaveClass('bg-surface')
  })

  it('closed shows only the header and the second line', () => {
    const view = describeHistory([
      historyEntry({ note: 'A note about this line', text: 'Draft' }),
    ])[0]
    render(
      <ol>
        <HistoryEntryItem view={view} open={false} onToggle={vi.fn()} />
      </ol>
    )

    expect(screen.queryByText('A note about this line')).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Changes' })).not.toBeInTheDocument()
    expect(screen.queryByText('No change')).not.toBeInTheDocument()
  })

  it('open shows the body', () => {
    const diffView = describeHistory([
      historyEntry({
        note: 'Note on diff',
        text: 'New line',
      }),
      historyEntry({ text: 'Old line' }),
    ])[0]
    const { rerender } = render(
      <ol>
        <HistoryEntryItem view={diffView} open={true} onToggle={vi.fn()} />
      </ol>
    )

    expect(screen.getByText('Note on diff')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Changes' })).toBeInTheDocument()

    const sameView = describeHistory([
      historyEntry({ note: null, text: 'Same' }),
      historyEntry({ text: 'Same' }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={sameView} open={true} onToggle={vi.fn()} />
      </ol>
    )
    expect(screen.getByText('No change')).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Changes' })).not.toBeInTheDocument()

    const clearView = describeHistory([
      historyEntry({ note: null, text: '' }),
      historyEntry({ text: 'Before clear' }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={clearView} open={true} onToggle={vi.fn()} />
      </ol>
    )
    expect(screen.queryByText('No change')).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Changes' })).not.toBeInTheDocument()

    const keptView = describeHistory([
      historyEntry({ action: 'kept', note: 'Kept note', text: null }),
      historyEntry({ text: 'Prior draft' }),
    ])[0]
    rerender(
      <ol>
        <HistoryEntryItem view={keptView} open={true} onToggle={vi.fn()} />
      </ol>
    )
    expect(screen.getByText('Kept note')).toBeInTheDocument()
    expect(screen.queryByText('No change')).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Changes' })).not.toBeInTheDocument()
  })
})
