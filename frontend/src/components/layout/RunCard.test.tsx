import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { job } from '../../test/factories'
import { RunCard, RunMark } from './RunCard'
import { runStatusOf } from './useRunStatus'

describe('RunCard', () => {
  it('renders nothing for idle state', () => {
    const { container } = render(
      <MemoryRouter>
        <RunCard slug="s" status={{ state: 'idle', stage: 'draft', processed: 0, total: 100 }} />
      </MemoryRouter>,
    )
    expect(container.firstChild).toBeNull()
  })

  it('renders nothing for unknown state', () => {
    const { container } = render(
      <MemoryRouter>
        <RunCard slug="s" status={{ state: 'unknown', stage: '', processed: 0, total: 0 }} />
      </MemoryRouter>,
    )
    expect(container.firstChild).toBeNull()
  })

  it('renders running state with details and link', () => {
    render(
      <MemoryRouter>
        <RunCard
          slug="s"
          status={{ state: 'running', stage: 'draft', processed: 1420, total: 3580 }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Running')).toBeInTheDocument()
    expect(screen.getByText('Draft')).toBeInTheDocument()
    expect(screen.getByText('1,420 of 3,580 lines')).toBeInTheDocument()

    const link = screen.getByRole('link')
    expect(link).toHaveAttribute('href', '/p/s/pipeline')

    const progressbar = screen.getByRole('progressbar', { name: 'Run progress' })
    expect(progressbar).toHaveAttribute('aria-valuenow', '1420')
    expect(progressbar).toHaveAttribute('aria-valuemax', '3580')
    expect(progressbar).toHaveAttribute('aria-valuemin', '0')
  })

  it.each([
    ['pausing', 'Pausing'],
    ['stopping', 'Stopping'],
  ] as const)('stays while the run is %s', (state, word) => {
    render(
      <MemoryRouter>
        <RunCard slug="s" status={{ state, stage: 'draft', processed: 100, total: 500 }} />
        <RunMark status={{ state, stage: 'draft', processed: 100, total: 500 }} />
      </MemoryRouter>,
    )
    expect(screen.getByText(word)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: `Run ${state}` })).toBeInTheDocument()
  })

  it('renders paused state with Paused label', () => {
    render(
      <MemoryRouter>
        <RunCard
          slug="s"
          status={{ state: 'paused', stage: 'draft', processed: 100, total: 500 }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Paused')).toBeInTheDocument()
    expect(screen.getByText('Draft')).toBeInTheDocument()
    expect(screen.getByText('100 of 500 lines')).toBeInTheDocument()
  })

  it('renders Starting when total is 0', () => {
    render(
      <MemoryRouter>
        <RunCard
          slug="s"
          status={{ state: 'running', stage: 'draft', processed: 0, total: 0 }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Starting')).toBeInTheDocument()
    const progressbar = screen.getByRole('progressbar', { name: 'Run progress' })
    expect(progressbar).toHaveAttribute('aria-valuenow', '0')
    expect(progressbar).toHaveAttribute('aria-valuemax', '0')
  })

  describe('rendered from a job through runStatusOf', () => {
    const draftFigures = {
      files: [{ path: 'a.ks', total: 3580, processed: 1420 }],
      stats: { lines_processed: 1420, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null },
    }

    it('Review shows its stage word and its own counts', () => {
      const running = job({
        status: 'running',
        ...draftFigures,
        stages: [
          { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
          { key: 'review', label: 'Review', state: 'current', done: 10, total: 50 },
        ],
      })
      render(
        <MemoryRouter>
          <RunCard slug="s" status={runStatusOf(running)} />
        </MemoryRouter>,
      )

      expect(screen.getByText('Running')).toBeInTheDocument()
      expect(screen.getByText('Review')).toBeInTheDocument()
      expect(screen.getByText('10 of 50 lines')).toBeInTheDocument()
      const progressbar = screen.getByRole('progressbar', { name: 'Run progress' })
      expect(progressbar).toHaveAttribute('aria-valuenow', '10')
      expect(progressbar).toHaveAttribute('aria-valuemax', '50')
    })

    it('Fluency shows its stage word and its own counts', () => {
      const running = job({
        status: 'running',
        ...draftFigures,
        stages: [
          { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
          { key: 'fluency', label: 'Fluency', state: 'current', done: 30, total: 86 },
        ],
      })
      render(
        <MemoryRouter>
          <RunCard slug="s" status={runStatusOf(running)} />
        </MemoryRouter>,
      )

      expect(screen.getByText('Running')).toBeInTheDocument()
      expect(screen.getByText('Fluency')).toBeInTheDocument()
      expect(screen.getByText('30 of 86 lines')).toBeInTheDocument()
      expect(screen.queryByText(/3,580|1,420/)).toBeNull()
    })

    it('Escalate shows its stage word and its own counts', () => {
      const running = job({
        status: 'running',
        ...draftFigures,
        stages: [
          { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
          { key: 'escalate', label: 'Escalate', state: 'current', done: 3, total: 5 },
        ],
      })
      render(
        <MemoryRouter>
          <RunCard slug="s" status={runStatusOf(running)} />
        </MemoryRouter>,
      )

      expect(screen.getByText('Running')).toBeInTheDocument()
      expect(screen.getByText('Escalate')).toBeInTheDocument()
      expect(screen.getByText('3 of 5 lines')).toBeInTheDocument()
      expect(screen.queryByText(/3,580|1,420/)).toBeNull()
    })

    it('Re-review shows its stage word and no count, never the Draft figures', () => {
      const running = job({
        status: 'running',
        ...draftFigures,
        stages: [
          { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
          { key: 'rereview', label: 'Re-review', state: 'current', done: null, total: 2 },
        ],
      })
      render(
        <MemoryRouter>
          <RunCard slug="s" status={runStatusOf(running)} />
        </MemoryRouter>,
      )

      expect(screen.getByText('Re-review')).toBeInTheDocument()
      expect(screen.queryByText(/3,580|1,420/)).toBeNull()
      const progressbar = screen.getByRole('progressbar', { name: 'Run progress' })
      expect(progressbar).toHaveAttribute('aria-valuenow', '0')
      expect(progressbar).toHaveAttribute('aria-valuemax', '0')
    })
  })
})

describe('RunCard waiting for a batch', () => {
  const waiting = (batch: unknown) =>
    job({
      status: 'running',
      stages: [{ key: 'draft', label: 'Draft', state: 'current', done: 0, total: 980 }],
      summary: { stage: 'draft', batch },
    })
  const row = (over: Record<string, unknown> = {}) => ({ id: 'b1', chunks: [0, 9], status: 'in_progress', done: 412, total: 980, ...over })
  const show = (j: ReturnType<typeof job>) =>
    render(
      <MemoryRouter>
        <RunCard slug="s" status={runStatusOf(j)} />
      </MemoryRouter>,
    )

  it('reads Running, Draft, waiting for batch, 412 of 980', () => {
    show(waiting([row()]))
    expect(screen.getByText('Running')).toBeInTheDocument()
    expect(screen.getByText('Draft, waiting for batch')).toBeInTheDocument()
    expect(screen.getByText('412 of 980')).toBeInTheDocument()
  })

  it('says in progress when no count is known', () => {
    show(waiting([row({ done: null })]))
    expect(screen.getByText('in progress')).toBeInTheDocument()
  })

  it('keeps the plain Draft text for a malformed batch summary', () => {
    show(waiting('junk'))
    expect(screen.getByText('Draft')).toBeInTheDocument()
    expect(screen.queryByText(/waiting for batch/)).toBeNull()
  })

  it('the bar follows the batch count', () => {
    show(waiting([row()]))
    const bar = screen.getByRole('progressbar', { name: 'Run progress' })
    expect(bar).toHaveAttribute('aria-valuenow', '412')
    expect(bar).toHaveAttribute('aria-valuemax', '980')
    expect((bar.firstChild as HTMLElement).style.width).toBe(`${(412 / 980) * 100}%`)
  })

  it('the bar is empty when no count is known', () => {
    show(waiting([row({ done: null })]))
    const bar = screen.getByRole('progressbar', { name: 'Run progress' })
    expect(bar).toHaveAttribute('aria-valuenow', '0')
    expect((bar.firstChild as HTMLElement).style.width).toBe('0%')
  })
})

describe('RunMark', () => {
  it('renders nothing for idle and unknown', () => {
    for (const state of ['idle', 'unknown'] as const) {
      const { container, unmount } = render(<RunMark status={{ state, stage: '', processed: 0, total: 0 }} />)
      expect(container.firstChild).toBeNull()
      unmount()
    }
  })
  it.each(['running', 'paused'] as const)('labels the %s dot', (state) => {
    render(<RunMark status={{ state, stage: '', processed: 0, total: 0 }} />)
    expect(screen.getByLabelText(`Run ${state}`)).toBeInTheDocument()
  })
})
