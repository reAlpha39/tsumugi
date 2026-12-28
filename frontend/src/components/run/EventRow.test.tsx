import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { ev } from '../../test/factories'
import * as rows from '../lines/diffRows'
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

  test('shows Route review for stage route_review, coloured like the other agent stages', () => {
    renderRow(ev({ stage: 'route_review', message: '180 lines in 2 routes' }))

    expect(screen.getByText('Route review')).toHaveClass('text-indigo')
  })

  test("a fallback event's message has class text-indigo", () => {
    renderRow(ev({ kind: 'fallback', message: 'Fallback answered #7' }))

    expect(screen.getByText('Fallback answered #7')).toHaveClass('text-indigo')
  })

  test("a warning event's message has class text-ochre-ink, like a retry", () => {
    renderRow(ev({ kind: 'warning', message: 'Style guide not written' }))

    expect(screen.getByText('Style guide not written')).toHaveClass('text-ochre-ink')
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
    // A multi-line detail (a failed event's tail) keeps both lines.
    const detail = 'Traceback line 1\nTraceback line 2'
    const failedEv = ev({ kind: 'failed', data: { detail } })

    const { rerender } = render(
      <ol>
        <EventRow event={failedEv} view="decisions" />
      </ol>,
    )
    expect(screen.queryByText(/Traceback line 1/)).toBeNull()

    rerender(
      <ol>
        <EventRow event={failedEv} view="verbose" />
      </ol>,
    )
    // The browser collapses the newline in the text node, so match the first line and check the second.
    expect(screen.getByText(/Traceback line 1/)).toHaveTextContent('Traceback line 2')
  })

  test('data.detail of an agent output event folds under a Show more toggle, closed', () => {
    const detail = 'Command exited with code 0.\nDirectory: D:\\tools'
    render(
      <ol>
        <EventRow event={ev({ kind: 'output', data: { detail } })} view="verbose" />
      </ol>,
    )
    const toggle = screen.getByText('Show more')
    expect(toggle.closest('details')).not.toHaveAttribute('open')
    expect(toggle.closest('details')).toHaveTextContent('Directory: D:\\tools')
  })

  test('the rest of a multi-line agent tool call folds too, in verbose only', () => {
    const detail = 'python -c "\nprint(1)"'
    const call = ev({ kind: 'tool', decision: true, message: 'run_command: python -c " …', data: { detail } })
    const { rerender } = render(
      <ol>
        <EventRow event={call} view="decisions" />
      </ol>,
    )
    expect(screen.queryByText('Show more')).toBeNull()
    rerender(
      <ol>
        <EventRow event={call} view="verbose" />
      </ol>,
    )
    expect(screen.getByText('Show more')).toBeInTheDocument()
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

  describe('line ids in the message', () => {
    const renderLinked = (event = ev(), slug: string | undefined = 's') =>
      render(
        <MemoryRouter>
          <ol>
            <EventRow event={event} view="decisions" slug={slug} />
          </ol>
        </MemoryRouter>,
      )

    test('an id listed in line_ids is a link to that line in Scripts, with its label', () => {
      renderLinked(ev({ kind: 'failed', message: "Lines #3366 failed: Runner error: blocked by agy's prompt filter", line_ids: [3366] }))

      const link = screen.getByRole('link', { name: 'Open line #3366' })
      expect(link).toHaveAttribute('href', '/p/s/lines?line=3366')
      expect(link).toHaveTextContent('#3366')
      expect(link.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
      expect(link.parentElement).toHaveTextContent("Lines #3366 failed: Runner error: blocked by agy's prompt filter")
    })

    test('a #n that is not in line_ids stays text', () => {
      renderLinked(ev({ message: 'Restored #2953 after #17', line_ids: [2953] }))

      expect(screen.getByRole('link', { name: 'Open line #2953' })).toHaveAttribute('href', '/p/s/lines?line=2953')
      expect(screen.queryByRole('link', { name: 'Open line #17' })).toBeNull()
      expect(screen.getByText(/after #17/)).toBeInTheDocument()
    })

    test('a longer number is not taken for a listed id it starts with', () => {
      renderLinked(ev({ message: 'Lines #123 failed', line_ids: [12] }))

      expect(screen.queryByRole('link')).toBeNull()
    })

    test('several ids each link', () => {
      renderLinked(ev({ message: 'Lines #12, #13 failed: boom', line_ids: [12, 13] }))

      expect(screen.getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/p/s/lines?line=12', '/p/s/lines?line=13'])
    })

    test('a message with no ids, or listed ids it does not mention, renders unchanged', () => {
      renderLinked(ev({ message: 'Chunk 3 sent', line_ids: [] }))
      expect(screen.queryByRole('link')).toBeNull()
      expect(screen.getByText('Chunk 3 sent')).toBeInTheDocument()

      renderLinked(ev({ message: 'Chunk 4 sent', line_ids: [5] }))
      expect(screen.queryByRole('link')).toBeNull()
    })

    test('without a slug the message is plain text, also outside a router', () => {
      renderRow(ev({ message: 'Lines #3366 failed', line_ids: [3366] }))

      expect(screen.queryByRole('link')).toBeNull()
      expect(screen.getByText('Lines #3366 failed')).toBeInTheDocument()
    })
  })

  describe('an auto-fix repair (data.diff)', () => {
    const repair = (diff: unknown, note: string | null = 'Fixed the punctuation') =>
      ev({
        stage: 'autofix',
        kind: 'fixed',
        decision: true,
        message: 'Line 12 fixed',
        data: { ...(note === null ? {} : { note }), diff },
      })

    test('shows the change as a word diff: the changed words are marked, with the + and − rows', () => {
      renderRow(repair({ before: 'The cat sat down', after: 'The dog sat down' }))

      const group = screen.getByRole('group', { name: 'Changes' })
      const [removed, added] = Array.from(group.querySelectorAll<HTMLElement>('[data-kind]'))
      expect(removed.getAttribute('data-kind')).toBe('del')
      expect(removed.firstElementChild).toHaveTextContent('−')
      expect(removed.querySelector('mark')).toHaveTextContent('cat')
      expect(added.getAttribute('data-kind')).toBe('add')
      expect(added.firstElementChild).toHaveTextContent('+')
      expect(added.querySelector('mark')).toHaveTextContent('dog')
      // The words that did not change are not marked.
      expect(within(group).getAllByText(/sat down/)).toHaveLength(2)
      expect(group.querySelectorAll('mark')).toHaveLength(2)
    })

    test('an added word and a removed word are each highlighted', () => {
      renderRow(repair({ before: 'It was very quiet', after: 'It was quiet tonight' }))

      const group = screen.getByRole('group', { name: 'Changes' })
      const marks = Array.from(group.querySelectorAll('mark')).map((mark) => mark.textContent?.trim())
      expect(marks).toContain('very')
      expect(marks).toContain('tonight')
    })

    test('no longer shows the whole old line struck through and the whole new line in green', () => {
      const { container } = renderRow(repair({ before: 'The cat sat down', after: 'The dog sat down' }))

      expect(container.querySelector('.line-through')).toBeNull()
      expect(screen.queryByText('The cat sat down')).toBeNull() // split into words and marks, not one paragraph
    })

    test('keeps the note above the diff, inside the row\'s left bar', () => {
      renderRow(repair({ before: 'The cat sat down', after: 'The dog sat down' }))

      const note = screen.getByText('Fixed the punctuation')
      const group = screen.getByRole('group', { name: 'Changes' })
      expect(note.compareDocumentPosition(group) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      const bar = note.parentElement as HTMLElement
      expect(bar).toContainElement(group)
      expect(bar).toHaveClass('ml-42', 'border-l-2', 'border-indigo')
    })

    test('a repair with a diff and no note still shows the diff', () => {
      renderRow(repair({ before: 'The cat sat down', after: 'The dog sat down' }, null))

      expect(screen.getByRole('group', { name: 'Changes' })).toBeInTheDocument()
    })

    test.each([
      ['no before', { after: 'The dog sat down' }],
      ['no after', { before: 'The cat sat down' }],
      ['a before that is not a string', { before: 7, after: 'The dog sat down' }],
      ['an after that is not a string', { before: 'The cat sat down', after: ['x'] }],
      ['a null diff', null],
      ['a diff that is not an object', 'The dog sat down'],
    ])('odd data (%s) shows no diff and does not stop the note showing', (_label, diff) => {
      renderRow(repair(diff))

      expect(screen.queryByRole('group', { name: 'Changes' })).toBeNull()
      expect(screen.getByText('Fixed the punctuation')).toBeInTheDocument()
    })

    test('toggling Decisions and Verbose does not compute the diff again, and a changed diff does', () => {
      const compute = vi.spyOn(rows, 'diffRows')
      const event = repair({ before: 'The cat sat down', after: 'The dog sat down' })
      const { rerender } = renderRow(event, 'decisions')
      expect(compute).toHaveBeenCalledTimes(1)

      rerender(
        <ol>
          <EventRow event={event} view="verbose" />
        </ol>,
      )
      expect(compute).toHaveBeenCalledTimes(1)
      expect(screen.getByRole('group', { name: 'Changes' })).toBeInTheDocument()

      rerender(
        <ol>
          <EventRow event={repair({ before: 'The cat sat down', after: 'The fox sat down' })} view="verbose" />
        </ol>,
      )
      expect(compute).toHaveBeenCalledTimes(2)
      expect(screen.getByText('fox')).toBeInTheDocument()
    })

    test('the same row can go from no diff to a diff and back, each time showing its own', () => {
      const odd = repair({ before: 1 }, null)
      const good = repair({ before: 'The cat sat down', after: 'The dog sat down' })
      const { rerender, container } = renderRow(odd)
      expect(container.querySelector('.border-l-2')).toBeNull()

      rerender(
        <ol>
          <EventRow event={good} view="decisions" />
        </ol>,
      )
      expect(screen.getByRole('group', { name: 'Changes' })).toBeInTheDocument()

      rerender(
        <ol>
          <EventRow event={odd} view="decisions" />
        </ol>,
      )
      expect(container.querySelector('.border-l-2')).toBeNull()
    })

    test('odd data and no note leaves the row with no bar at all', () => {
      const { container } = renderRow(repair({ before: 1 }, null))

      expect(container.querySelector('.border-l-2')).toBeNull()
    })
  })
})

test('stacks the message and unindents notes and details in a narrow log', () => {
  renderRow(ev({ message: 'A message', decision: true, kind: 'failed', data: { note: 'A note', detail: 'A detail' } }), 'verbose')
  const message = screen.getByText('A message')
  expect(message.parentElement).toHaveClass('@max-[480px]:flex-wrap')
  expect(message).toHaveClass('@max-[480px]:basis-full')
  for (const text of ['A note', 'A detail']) expect(screen.getByText(text).parentElement).toHaveClass('ml-42', '@max-[480px]:ml-0')
})

test('only paths and identifiers can break inside a token in messages and details', () => {
  renderRow(ev({ message: 'A supercalifragilisticexpialidocious C:\\verylongfolder\\file.scn', kind: 'failed', data: { detail: 'Detail supercalifragilisticexpialidocious C:\\verylongfolder\\file.scn' } }), 'verbose')
  const paths = screen.getAllByText('C:\\verylongfolder\\file.scn')
  expect(paths).toHaveLength(2)
  for (const path of paths) expect(path).toHaveClass('wrap-anywhere')
  const message = paths[0].parentElement!
  const detail = paths[1].parentElement!
  expect(message).not.toHaveClass('wrap-anywhere', 'break-words')
  expect(detail).not.toHaveClass('wrap-anywhere', 'break-words')
  expect(message).not.toHaveClass('overflow-x-auto')
  expect(detail).not.toHaveClass('overflow-x-auto')
})

test('long non-hex identifiers wrap in messages and details', () => {
  const id = 'job_' + 'zQ7'.repeat(30)
  renderRow(ev({ message: `Job ${id}`, kind: 'failed', data: { detail: `Failed ${id}` } }), 'verbose')
  for (const token of screen.getAllByText(id)) expect(token).toHaveClass('wrap-anywhere')
})

test('punctuated identifiers and all-letter hexadecimal IDs can wrap', () => {
  const id = 'job_' + 'zQ7'.repeat(30)
  const hex = 'deadbeefdeadbeefdeadbeef'
  renderRow(ev({ message: `(${id}): ${hex}`, kind: 'failed', data: { detail: `(${id}): ${hex}` } }), 'verbose')
  for (const token of screen.getAllByText(`(${id}):`)) expect(token).toHaveClass('wrap-anywhere')
  for (const token of screen.getAllByText(hex)) expect(token).toHaveClass('wrap-anywhere')
})
