import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'
import { freezeNow, localIso } from '../../test/clock'
import { ev } from '../../test/factories'
import type { FailureEntry } from './failures'
import { FailureCard } from './FailureCard'

describe('FailureCard', () => {
  beforeEach(() => {
    freezeNow()
  })

  function entry(overrides: Partial<FailureEntry> = {}): FailureEntry {
    return {
      key: 'f-1',
      kind: 'failed',
      chunk: 12,
      file: 'a.ks',
      lineIds: [1, 2],
      error: 'Runner error: timeout',
      detail: null,
      at: localIso(9, 24, 12, 51, 3),
      steps: [],
      ...overrides,
    }
  }

  function renderCard(item: FailureEntry) {
    return render(
      <ol>
        <FailureCard entry={item} />
      </ol>,
    )
  }

  it('a failed entry shows pill Failed (bg-crimson-tint), the meta text 12:51:03, a.ks, Chunk 12, 26 lines, the error, the detail (multi-line kept), the steps with their times, and Lines #1, #2, ...; the li has bg-bad-bg', () => {
    const lineIds = Array.from({ length: 26 }, (_, i) => i + 1)
    const step1 = ev({ id: 1, created_at: localIso(9, 24, 12, 51, 5), message: 'Retrying chunk (1/3)' })
    const step2 = ev({ id: 2, created_at: localIso(9, 24, 12, 51, 10), message: 'Retrying chunk (2/3)' })

    const { container } = renderCard(
      entry({
        kind: 'failed',
        at: localIso(9, 24, 12, 51, 3),
        file: 'a.ks',
        chunk: 12,
        lineIds,
        error: 'Runner error: prompt stalled',
        detail: 'Line 1 detail\nLine 2 detail',
        steps: [step1, step2],
      }),
    )

    const li = container.querySelector('li')
    expect(li).toHaveClass('bg-bad-bg')
    expect(li).toHaveClass('border-bad-line')

    const pill = screen.getByText('Failed')
    expect(pill).toBeInTheDocument()
    expect(pill.closest('span')).toHaveClass('bg-crimson-tint')

    expect(screen.getByText('12:51:03, a.ks, Chunk 12, 26 lines')).toBeInTheDocument()
    expect(screen.getByText(/Lines #1, #2, #3, #4, #5, #6, #7, #8 and 18 more/)).toBeInTheDocument()
    expect(screen.getByText('Runner error: prompt stalled')).toBeInTheDocument()

    const detailP = screen.getByText(/Line 1 detail/)
    expect(detailP).toHaveClass('whitespace-pre-wrap')
    expect(detailP).toHaveTextContent('Line 1 detail Line 2 detail')

    expect(screen.getByText(/Retrying chunk \(1\/3\)/)).toBeInTheDocument()
    expect(screen.getByText(/Retrying chunk \(2\/3\)/)).toBeInTheDocument()
    expect(screen.getByText('12:51:05')).toBeInTheDocument()
    expect(screen.getByText('12:51:10')).toBeInTheDocument()
  })

  it('a saved-log-only entry (all nulls, 2 line ids) shows 2 lines as its whole meta text, no time, file or chunk', () => {
    renderCard(
      entry({
        kind: 'failed',
        at: null,
        file: null,
        chunk: null,
        lineIds: [10, 11],
        error: 'No reply within 600 s.',
        detail: null,
        steps: [],
      }),
    )

    expect(screen.getByText('Failed')).toBeInTheDocument()
    expect(screen.getByText('2 lines')).toBeInTheDocument()
    expect(screen.queryByText(/Chunk/)).not.toBeInTheDocument()
    expect(screen.getByText('Lines #10, #11')).toBeInTheDocument()
  })

  it('a recovered entry has pill Recovered (bg-ochre-tint), bg-need-bg, no error paragraph and its steps with border-ochre', () => {
    const step = ev({ id: 5, created_at: '2026-10-24T12:52:00Z', message: 'Ladder recovered' })
    const { container } = renderCard(
      entry({
        kind: 'recovered',
        at: '2026-10-24T12:52:00Z',
        file: 'b.ks',
        chunk: 4,
        lineIds: [100],
        error: null,
        detail: null,
        steps: [step],
      }),
    )

    const li = container.querySelector('li')
    expect(li).toHaveClass('bg-need-bg')
    expect(li).toHaveClass('border-need-line')

    const pill = screen.getByText('Recovered')
    expect(pill.closest('span')).toHaveClass('bg-ochre-tint')

    expect(screen.queryByRole('paragraph', { name: /error/i })).not.toBeInTheDocument()

    const stepLi = screen.getByText(/Ladder recovered/).closest('li')
    expect(stepLi).toHaveClass('border-ochre')
    expect(stepLi).toHaveClass('bg-need-why')
  })

  it('a run entry has pill Run failed, Whole run, no Lines text and no line count', () => {
    renderCard(
      entry({
        kind: 'run',
        at: null,
        file: null,
        chunk: null,
        lineIds: [],
        error: 'Run stopped: cancelled by user',
        detail: null,
        steps: [],
      }),
    )

    const pill = screen.getByText('Run failed')
    expect(pill.closest('span')).toHaveClass('bg-crimson-tint')
    expect(screen.getByText('Whole run')).toBeInTheDocument()
    expect(screen.queryByText(/line/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/Lines/)).not.toBeInTheDocument()
  })

  it('in a batched run, an entry with no lines reads Failed, not Run failed', () => {
    render(
      <MemoryRouter>
        <ul>
          <FailureCard batched entry={entry({ kind: 'run', at: null, file: null, chunk: null, lineIds: [],
            error: 'HTTP 403', detail: null, steps: [] })} />
        </ul>
      </MemoryRouter>,
    )
    expect(screen.getByText('Failed')).toBeInTheDocument()
    expect(screen.queryByText('Run failed')).toBeNull()
    expect(screen.queryByText('Whole run')).toBeNull()
  })

  it('107 line ids show and 99 more; one line gives 1 line', () => {
    const lineIds107 = Array.from({ length: 107 }, (_, i) => i + 1)
    const { rerender } = renderCard(
      entry({
        kind: 'failed',
        lineIds: lineIds107,
      }),
    )

    expect(screen.getByText(/and 99 more/)).toBeInTheDocument()
    expect(screen.getByText(/107 lines/)).toBeInTheDocument()

    rerender(
      <ol>
        <FailureCard
          entry={entry({
            kind: 'failed',
            lineIds: [42],
          })}
        />
      </ol>,
    )

    expect(screen.getByText(/1 line/)).toBeInTheDocument()
    expect(screen.getByText('Lines #42')).toBeInTheDocument()
  })

  it('with a slug, each listed line id links to that line in Scripts and "and N more" stays text', () => {
    const lineIds = Array.from({ length: 10 }, (_, i) => i + 1)
    render(
      <MemoryRouter>
        <ol>
          <FailureCard entry={entry({ lineIds })} slug="s" />
        </ol>
      </MemoryRouter>,
    )

    const links = screen.getAllByRole('link')
    expect(links).toHaveLength(8)
    expect(links[2]).toHaveAttribute('href', '/p/s/lines?line=3')
    expect(links[2]).toHaveAccessibleName('Open line #3')
    expect(links[0].closest('p')).toHaveTextContent('Lines #1, #2, #3, #4, #5, #6, #7, #8 and 2 more')
  })

  it('without a slug the line ids are plain text', () => {
    renderCard(entry({ lineIds: [4, 5] }))

    expect(screen.queryByRole('link')).toBeNull()
    expect(screen.getByText('Lines #4, #5')).toBeInTheDocument()
  })
})
