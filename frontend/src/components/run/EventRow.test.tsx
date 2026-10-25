import { render, screen } from '@testing-library/react'
import { ev } from '../../test/factories'
import { formatTime } from './figures'
import { EventRow } from './EventRow'

function renderRow(event = ev(), view: 'decisions' | 'verbose' = 'decisions') {
  return render(
    <ol>
      <EventRow event={event} view={view} />
    </ol>,
  )
}

describe('EventRow', () => {
  test('shows formatTime(created_at), the stage label and the message', () => {
    const event = ev({ created_at: '2026-10-22T04:05:06Z', stage: 'draft', message: 'Chunk 1 sent' })
    renderRow(event)

    expect(screen.getByText(formatTime(event.created_at))).toBeInTheDocument()
    expect(screen.getByText('Draft')).toBeInTheDocument()
    expect(screen.getByText('Chunk 1 sent')).toBeInTheDocument()
  })

  test('shows QC for stage qc', () => {
    const event = ev({ stage: 'qc', message: 'QC check passed' })
    renderRow(event)

    expect(screen.getByText('QC')).toBeInTheDocument()
  })

  test("a failed event's message has class text-crimson", () => {
    const event = ev({ kind: 'failed', message: 'Failed chunk' })
    renderRow(event)

    const msg = screen.getByText('Failed chunk')
    expect(msg).toHaveClass('text-crimson')
  })

  test('a decision event with data.note shows the note in both views, a non-decision event with a note shows none', () => {
    const note = 'Decision note text'
    const decisionEv = ev({ decision: true, data: { note } })
    const nonDecisionEv = ev({ decision: false, data: { note } })

    const { rerender } = render(
      <ol>
        <EventRow event={decisionEv} view="decisions" />
      </ol>,
    )
    expect(screen.getByText(note)).toBeInTheDocument()

    rerender(
      <ol>
        <EventRow event={decisionEv} view="verbose" />
      </ol>,
    )
    expect(screen.getByText(note)).toBeInTheDocument()

    rerender(
      <ol>
        <EventRow event={nonDecisionEv} view="verbose" />
      </ol>,
    )
    expect(screen.queryByText(note)).toBeNull()

    rerender(
      <ol>
        <EventRow event={nonDecisionEv} view="decisions" />
      </ol>,
    )
    expect(screen.queryByText(note)).toBeNull()
  })

  test('data.detail of a failed event shows in verbose and not in decisions', () => {
    const detail = 'Traceback failure details'
    const failedEv = ev({ kind: 'failed', data: { detail } })

    const { rerender } = render(
      <ol>
        <EventRow event={failedEv} view="decisions" />
      </ol>,
    )
    expect(screen.queryByText(detail)).toBeNull()

    rerender(
      <ol>
        <EventRow event={failedEv} view="verbose" />
      </ol>,
    )
    expect(screen.getByText(detail)).toBeInTheDocument()
  })

  test('detail on a retry event shows in neither', () => {
    const detail = 'Retry details'
    const retryEv = ev({ kind: 'retry', data: { detail } })

    const { rerender } = render(
      <ol>
        <EventRow event={retryEv} view="decisions" />
      </ol>,
    )
    expect(screen.queryByText(detail)).toBeNull()

    rerender(
      <ol>
        <EventRow event={retryEv} view="verbose" />
      </ol>,
    )
    expect(screen.queryByText(detail)).toBeNull()
  })
})
