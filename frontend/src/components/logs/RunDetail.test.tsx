import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../../services/api'
import * as copyModule from '../common/copyText'
import { freezeNow, localIso } from '../../test/clock'
import { deferred } from '../../test/deferred'
import { ev, job } from '../../test/factories'
import type { EventOut, JobOut } from '../../types'
import { RunDetail } from './RunDetail'

describe('RunDetail', () => {
  beforeEach(() => {
    freezeNow()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  const entries = () => screen.getByRole('region', { name: 'Run entries' })
  const jobsById = new Map<number, JobOut>()
  const eventsById = new Map<number, EventOut[]>()

  function showRun(j: JobOut, events: EventOut[] = [], onRefresh?: () => void) {
    jobsById.set(j.id, j)
    eventsById.set(j.id, events)
    vi.spyOn(api, 'getJob').mockImplementation((_, id) => Promise.resolve(jobsById.get(id) ?? j))
    vi.spyOn(api, 'getJobLog').mockImplementation((_, id, opts) => {
      const all = eventsById.get(id) ?? events
      const after = opts?.after ?? 0
      const limit = opts?.limit ?? 200
      const filtered = all.filter((e) => e.id > after)
      return Promise.resolve(filtered.slice(0, limit))
    })
    return render(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={j.id} onRefresh={onRefresh} />
      </MemoryRouter>,
    )
  }

  it('a Reference run counts failed batches, not chunks', async () => {
    showRun(job({ id: 33, kind: 'prepare', status: 'done_with_errors', chunks_total: 21,
      summary: { asked: 10, proposed: 1, declined: 0 }, log: [{ line_ids: [], error: 'HTTP 429' }] }))
    expect(await screen.findByText('1 of 21 batches failed')).toBeInTheDocument()
    expect(screen.queryByText('Run failed')).toBeNull()
  })

  it('a Name speakers run with no failures opens on Verbose', async () => {
    showRun(job({ id: 34, kind: 'names', status: 'done', summary: { names: { named: 1, unnamed: 0 } } }),
      [ev({ id: 1, kind: 'info', decision: false, message: 'Named 1 speaker: 少女 → Girl' })])
    expect(await screen.findByText('Named 1 speaker: 少女 → Girl')).toBeInTheDocument()
  })

  it('a pipeline run keeps its strip', async () => {
    showRun(job({ id: 30, status: 'done' }))
    const strip = await screen.findByText('Failed chunks')
    expect(strip).toBeInTheDocument()
    for (const label of ['Lines', 'Average reply', 'Tokens']) expect(screen.getByText(label)).toBeInTheDocument()
  })

  it('an Audit terms run shows its result instead of lines and chunks', async () => {
    showRun(job({ id: 31, kind: 'audit', status: 'done',
      summary: { audit: { checked: 846, accepted: 22, judged: 8, declined: 3, waiting: 15, sent_back: 16 } } }))
    expect(await screen.findByText('Sent back')).toBeInTheDocument()
    expect(screen.getByText('846')).toBeInTheDocument()
    expect(screen.queryByText('Failed chunks')).toBeNull()
    expect(screen.queryByText('Lines')).toBeNull()
  })

  it('an Extract run names the scripts it could not read', async () => {
    showRun(job({ id: 32, kind: 'extract', status: 'done',
      summary: { import: { new: 1, kept: 0, moved: 0, orphaned: 0, unreadable: ['setup'] } } }))
    expect(await screen.findByText('Unreadable')).toBeInTheDocument()
    expect(screen.getByText('setup')).toBeInTheDocument()
  })

  it("the strip shows the run's figures", async () => {
    const j = job({
      id: 12,
      chunks_total: 132,
      started_at: localIso(9, 24, 12, 38),
      runner: { name: 'agy-gemini' },
      files: [{ path: 'a.ks', total: 3556, processed: 3556 }],
      log: Array.from({ length: 7 }, (_, i) => ({
        line_ids: [i + 1],
        error: `Err ${i}`,
      })),
      stats: {
        lines_processed: 3556,
        accepted: 3556,
        retries: 0,
        tokens_in: 1_200_000,
        tokens_out: 88_000,
        avg_latency_ms: 54000,
      },
    })

    const { container } = showRun(j)
    await waitFor(() => expect(entries()).toBeInTheDocument())

    const card = screen.getByRole('region', { name: 'Run detail' })
    expect(card).toHaveClass('@container')

    const dl = container.querySelector('dl')
    expect(dl).toHaveClass('grid', 'grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]')
    expect(dl?.querySelectorAll('dd')).toHaveLength(7)
    dl?.querySelectorAll('dd').forEach((value) => expect(value).toHaveClass('break-normal'))

    expect(screen.getByText('Started').nextElementSibling).toHaveTextContent('24 Oct 12:38')
    expect(screen.getByText('Runner').nextElementSibling).toHaveTextContent('agy-gemini')
    expect(screen.getByText('Lines', { selector: 'dt' }).nextElementSibling).toHaveTextContent('3,556')

    const failedChunksDd = screen.getByText('Failed chunks').nextElementSibling
    expect(failedChunksDd).toHaveTextContent('7')
    expect(failedChunksDd).toHaveClass('text-crimson')

    const avgReplyDd = screen.getByText('Average reply').nextElementSibling
    expect(avgReplyDd).toHaveTextContent(/^54 s$/)
    expect(screen.getByTitle('Input tokens')).toHaveTextContent('1.2M in')
    expect(screen.getByTitle('Output tokens')).toHaveTextContent('88k out')

    // With no failed chunks: 0 and not crimson
    const jClean = job({
      id: 13,
      log: [],
    })
    const { unmount } = showRun(jClean)
    await waitFor(() => expect(screen.getAllByRole('region', { name: 'Run entries' }).length).toBe(2))
    const cleanDd = screen.getAllByText('Failed chunks')[1].nextElementSibling
    expect(cleanDd).toHaveTextContent('0')
    expect(cleanDd).not.toHaveClass('text-crimson')
    unmount()
  })

  it('figures that come from events show n/a', async () => {
    const naJob = job({
      id: 14,
      runner: {},
      stats: {
        lines_processed: 0,
        accepted: 0,
        retries: 0,
        tokens_in: null,
        tokens_out: null,
        avg_latency_ms: null,
      },
    })

    showRun(naJob)
    await waitFor(() => expect(entries()).toBeInTheDocument())

    const runnerDd = screen.getByText('Runner').nextElementSibling
    expect(runnerDd).toHaveTextContent('n/a')

    const avgDd = screen.getByText('Average reply').nextElementSibling
    expect(avgDd).toHaveTextContent('n/a')
    expect(avgDd).toHaveTextContent(/^n\/a$/)
    expect(screen.getByText('Tokens').nextElementSibling).toHaveTextContent('n/a')
  })

  it('shows tokens and cost in separate cells', async () => {
    showRun(
      job({
        id: 16,
        stats: {
          lines_processed: 1, accepted: 1, retries: 0, tokens_in: 1_200_000, tokens_out: 88_000,
          avg_latency_ms: 3400, cost: 2.05, batch_cost: 1.84, cost_partial: false,
        },
      }),
    )
    await waitFor(() => expect(entries()).toBeInTheDocument())
    expect(screen.getByTitle('Input tokens')).toHaveTextContent('1.2M in')
    expect(screen.getByTitle('Output tokens')).toHaveTextContent('88k out')
    expect(screen.getByText('Cost').nextElementSibling).toHaveTextContent('$2.05 (batch $1.84)')
  })

  it('the default view is Failures when the run had failures, else Decisions', async () => {
    const jWithFailures = job({
      id: 15,
      log: [{ line_ids: [1], error: 'err' }],
    })

    const { rerender } = showRun(jWithFailures)
    await waitFor(() => expect(entries()).toBeInTheDocument())

    const failuresBtn = screen.getByRole('button', { name: 'Failures' })
    const decisionsBtn = screen.getByRole('button', { name: 'Decisions' })
    expect(failuresBtn).toHaveAttribute('aria-pressed', 'true')
    expect(decisionsBtn).toHaveAttribute('aria-pressed', 'false')

    // Picking Decisions keeps it after Refresh
    fireEvent.click(decisionsBtn)
    expect(decisionsBtn).toHaveAttribute('aria-pressed', 'true')

    const refreshBtn = screen.getByRole('button', { name: 'Refresh' })
    fireEvent.click(refreshBtn)
    await waitFor(() => expect(decisionsBtn).toHaveAttribute('aria-pressed', 'true'))

    // Without failures, default is Decisions
    const jClean = job({
      id: 16,
      log: [],
    })
    jobsById.set(jClean.id, jClean)
    eventsById.set(jClean.id, [])
    rerender(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={jClean.id} />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByRole('button', { name: 'Decisions' })).toHaveAttribute('aria-pressed', 'true'))
  })

  it('a whole-run failure shows its error details', async () => {
    const stop = 'Run stopped: Batch b-1: 2 of 2 chunks failed; they were not sent as normal calls'
    const j = job({ id: 18, log: [{ line_ids: [], error: stop }] })
    const events: EventOut[] = [
      ev({
        id: 1, kind: 'failed', line_ids: [], message: stop,
        data: { diagnostics: { runner: 'batchy', attempts: [{ title: 'Chunk 3', response: null, reason: '400: bad body' }] } },
      }),
    ]
    showRun(j, events)
    await waitFor(() => expect(entries()).toBeInTheDocument())
    fireEvent.click(screen.getByText('Error details'))
    expect(screen.getByText('Chunk 3')).toBeInTheDocument()
    expect(screen.getByText('Rejection reason: 400: bad body')).toBeInTheDocument()
  })

  it('Failures lists failed and recovered chunks and counts only the failed ones', async () => {
    const j = job({
      id: 17,
      chunks_total: 132,
      log: [{ line_ids: [5, 6], error: 'Runner error: x' }],
    })
    const events: EventOut[] = [
      ev({
        id: 1,
        kind: 'failed',
        line_ids: [5, 6],
        message: 'Runner error: x',
        data: { chunk_index: 3, diagnostics: { runner: 'runner-a', attempts: [{ response: '{bad}', reason: 'Invalid reply' }] } },
      }),
      ev({ id: 2, kind: 'retry', data: { chunk_index: 3 }, message: 'Retry 1' }),
      ev({ id: 3, kind: 'retry', data: { chunk_index: 3 }, message: 'Retry 2' }),
      ev({
        id: 4,
        kind: 'retry',
        data: { chunk_index: 9, note: 'Ladder retry' },
        line_ids: [20],
        message: 'Ladder retry of chunk 9',
      }),
    ]

    showRun(j, events)
    await waitFor(() => expect(entries()).toBeInTheDocument())

    expect(screen.getByText('1 of 132 chunks failed, 1 recovered')).toBeInTheDocument()
    expect(screen.getByText('Runner error: x')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Error details'))
    expect(screen.getByText('Runner: runner-a')).toBeInTheDocument()
    expect(screen.getByText('{bad}')).toBeInTheDocument()
    expect(screen.getByText(/Chunk 3/)).toBeInTheDocument()
    expect(screen.getByText('Recovered')).toBeInTheDocument()
    expect(screen.getByText(/Chunk 9/)).toBeInTheDocument()

    const failedChunksDd = screen.getByText('Failed chunks').nextElementSibling
    expect(failedChunksDd).toHaveTextContent('1')

    // With chunks_total: 0
    const jZero = job({
      id: 18,
      chunks_total: 0,
      log: [{ line_ids: [1], error: 'failed item' }],
    })
    const { unmount } = showRun(jZero)
    await waitFor(() => expect(screen.getByText('1 failed')).toBeInTheDocument())
    unmount()
  })

  it('the Failures view links the failing line ids to their lines', async () => {
    const j = job({ id: 22, log: [{ line_ids: [3366], error: 'Runner error: blocked' }] })
    showRun(j, [])
    await waitFor(() => expect(entries()).toBeInTheDocument())

    expect(screen.getByRole('link', { name: 'Open line #3366' })).toHaveAttribute('href', '/p/s/lines?line=3366')
  })

  it('a line id in an event message links to that line in Scripts, in both views', async () => {
    const j = job({ id: 21, log: [] })
    const events: EventOut[] = [
      ev({ id: 1, decision: true, kind: 'failed', message: 'Lines #3366 failed: Runner error', line_ids: [3366] }),
      ev({ id: 2, decision: false, kind: 'info', message: 'Restored #2953 to the text from before Fluency', line_ids: [2953] }),
    ]

    showRun(j, events)
    await waitFor(() => expect(entries()).toBeInTheDocument())
    expect(screen.getByRole('link', { name: 'Open line #3366' })).toHaveAttribute('href', '/p/s/lines?line=3366')

    fireEvent.click(screen.getByRole('button', { name: 'Verbose' }))
    expect(screen.getByRole('link', { name: 'Open line #3366' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open line #2953' })).toHaveAttribute('href', '/p/s/lines?line=2953')
  })

  it('Decisions and Verbose show the run events like the Live log', async () => {
    const j = job({ id: 19, log: [] })
    const events: EventOut[] = [
      ev({
        id: 1,
        decision: true,
        kind: 'failed',
        message: 'Failed decision',
        data: { note: 'A decision note', detail: 'Secret fail detail' },
      }),
      ev({ id: 2, decision: false, kind: 'info', message: 'An info message' }),
      ev({ id: 3, decision: false, kind: 'chunk_sent', message: 'Chunk sent' }),
    ]

    showRun(j, events)
    await waitFor(() => expect(entries()).toBeInTheDocument())

    // Defaults to Decisions because log is empty
    expect(screen.getByRole('button', { name: 'Decisions' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('1 event')).toBeInTheDocument()
    expect(screen.getByText('Failed decision')).toBeInTheDocument()
    expect(screen.getByText('A decision note')).toBeInTheDocument()
    expect(screen.queryByText('Secret fail detail')).not.toBeInTheDocument()
    expect(screen.queryByText('An info message')).not.toBeInTheDocument()

    // Switch to Verbose
    fireEvent.click(screen.getByRole('button', { name: 'Verbose' }))
    expect(screen.getByText('3 events')).toBeInTheDocument()
    expect(screen.getByText('An info message')).toBeInTheDocument()
    expect(screen.getByText('Chunk sent')).toBeInTheDocument()
    expect(screen.getByText('Secret fail detail')).toBeInTheDocument()

    // Switch to Failures: does not render EventRows
    fireEvent.click(screen.getByRole('button', { name: 'Failures' }))
    expect(screen.getByText('No failures in this run.')).toBeInTheDocument()
    expect(screen.queryByText('An info message')).not.toBeInTheDocument()
  })

  it('a run whose events are gone (Review Focus 2)', async () => {
    const j = job({
      id: 20,
      status: 'done_with_errors',
      finished_at: localIso(9, 24, 14, 0),
      log: [
        { line_ids: [4, 5], error: 'No reply within 600 s.' },
        { line_ids: [], error: 'Run stopped: x' },
      ],
      stats: {
        lines_processed: 0,
        accepted: 0,
        retries: 0,
        tokens_in: null,
        tokens_out: null,
        avg_latency_ms: null,
      },
    })

    showRun(j, [])
    await waitFor(() => expect(entries()).toBeInTheDocument())

    // Defaults to Failures (since log has 2 items)
    expect(screen.getByText('No reply within 600 s.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open line #4' }).closest('p')).toHaveTextContent('Lines #4, #5')
    expect(screen.getByText('Whole run')).toBeInTheDocument()
    expect(screen.getByText('Details of this run are no longer kept.')).toBeInTheDocument()
    expect(screen.queryByText(/Chunk/)).not.toBeInTheDocument()

    // Average reply is n/a
    const avgDd = screen.getByText('Average reply').nextElementSibling
    expect(avgDd).toHaveTextContent('n/a')

    // Switch to Decisions
    fireEvent.click(screen.getByRole('button', { name: 'Decisions' }))
    expect(screen.getByText('Details of this run are no longer kept.')).toBeInTheDocument()
    expect(screen.queryByText('No decisions in this run. Switch to Verbose to see every step.')).not.toBeInTheDocument()
    expect(entries().querySelectorAll('li').length).toBe(0)

    // Switch to Verbose
    fireEvent.click(screen.getByRole('button', { name: 'Verbose' }))
    expect(screen.getByText('Details of this run are no longer kept.')).toBeInTheDocument()
    expect(screen.queryByText('No events yet.')).not.toBeInTheDocument()
    expect(entries().querySelectorAll('li').length).toBe(0)
  })

  it('a run still going with no events yet is not told its details are gone', async () => {
    const j = job({
      id: 21,
      status: 'running',
      finished_at: null,
      log: [],
    })

    showRun(j, [])
    await waitFor(() => expect(entries()).toBeInTheDocument())

    expect(screen.queryByText('Details of this run are no longer kept.')).not.toBeInTheDocument()

    const runPageLink = screen.getByRole('link', { name: 'Pipeline' })
    expect(runPageLink).toHaveAttribute('href', '/p/s/pipeline')
    expect(screen.getByText(/This run is still going, so this is a snapshot\./)).toBeInTheDocument()

    // In Verbose: shows 'No events yet.'
    fireEvent.click(screen.getByRole('button', { name: 'Verbose' }))
    expect(screen.getByText('No events yet.')).toBeInTheDocument()
  })

  it('a trimmed run explains a thin Verbose view', async () => {
    const jTrimmed = job({
      id: 22,
      summary: { trimmed: true },
      log: [],
    })
    const events = [ev({ id: 1, kind: 'info', message: 'Hello' })]

    const { rerender } = showRun(jTrimmed, events)
    await waitFor(() => expect(entries()).toBeInTheDocument())

    // In Decisions: notice does NOT show
    expect(screen.queryByText(/Chunk, context and reply events of this run are no longer kept/)).not.toBeInTheDocument()

    // Switch to Failures: notice does NOT show
    fireEvent.click(screen.getByRole('button', { name: 'Failures' }))
    expect(screen.queryByText(/Chunk, context and reply events of this run are no longer kept/)).not.toBeInTheDocument()

    // Switch to Verbose: notice DOES show
    fireEvent.click(screen.getByRole('button', { name: 'Verbose' }))
    expect(screen.getByText('Chunk, context and reply events of this run are no longer kept. Decisions, retries and failures are.')).toBeInTheDocument()

    // Without trimmed: never shows in Verbose
    const jUntrimmed = job({
      id: 23,
      summary: { trimmed: false },
      log: [],
    })
    jobsById.set(jUntrimmed.id, jUntrimmed) // the mock would otherwise answer run 23 with run 22
    rerender(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={jUntrimmed.id} />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.queryByText(/Chunk, context and reply events/)).not.toBeInTheDocument())
  })

  it('Refresh reads the run again and keeps what is on screen', async () => {
    const j1 = job({ id: 24, runner: { name: 'v1' } })
    const j2 = job({ id: 24, runner: { name: 'v2' } })
    const getJobSpy = vi.spyOn(api, 'getJob').mockResolvedValueOnce(j1)
    vi.spyOn(api, 'getJobLog').mockResolvedValue([])
    const onRefresh = vi.fn()

    showRun(j1, [], onRefresh)
    await waitFor(() => expect(entries()).toBeInTheDocument())
    const initialEntriesNode = entries()

    const d2 = deferred<JobOut>()
    getJobSpy.mockReturnValueOnce(d2.promise)

    const refreshBtn = screen.getByRole('button', { name: 'Refresh' })
    fireEvent.click(refreshBtn)

    expect(onRefresh).toHaveBeenCalledTimes(1)
    expect(getJobSpy).toHaveBeenCalledTimes(2)
    expect(refreshBtn).toBeDisabled()

    // Old entries still shown
    expect(screen.getByText('v1')).toBeInTheDocument()

    d2.resolve(j2)
    await waitFor(() => expect(screen.getByText('v2')).toBeInTheDocument())
    expect(entries()).toBe(initialEntriesNode)
  })

  it('a failed load says so and Try again reads again', async () => {
    const getJobSpy = vi.spyOn(api, 'getJob').mockRejectedValueOnce(new Error('Network error'))
    vi.spyOn(api, 'getJobLog').mockResolvedValue([])

    render(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={25} />
      </MemoryRouter>,
    )

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Could not load this run.')

    const jGood = job({ id: 25, runner: { name: 'rescued' } })
    getJobSpy.mockResolvedValueOnce(jGood)

    const tryAgainBtn = screen.getByRole('button', { name: 'Try again' })
    fireEvent.click(tryAgainBtn)

    await waitFor(() => expect(screen.getByText('rescued')).toBeInTheDocument())

    // A failing refresh after a good read keeps rows and shows alert
    const jdFail = deferred<JobOut>()
    getJobSpy.mockReturnValueOnce(jdFail.promise)

    const refreshBtn = screen.getByRole('button', { name: 'Refresh' })
    fireEvent.click(refreshBtn)
    jdFail.reject(new Error('Refresh failed'))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Could not refresh the run. Showing the last snapshot.',
      )
    })
    expect(screen.getByText('rescued')).toBeInTheDocument()
  })

  it('a slower reply for another run does not show (Review Focus 1)', async () => {
    const d1Job = deferred<JobOut>()
    const d1Log = deferred<EventOut[]>()
    const d2Job = deferred<JobOut>()
    const d2Log = deferred<EventOut[]>()

    vi.spyOn(api, 'getJob').mockImplementation((_, id) => {
      return id === 1 ? d1Job.promise : d2Job.promise
    })
    vi.spyOn(api, 'getJobLog').mockImplementation((_, id) => {
      return id === 1 ? d1Log.promise : d2Log.promise
    })

    const { rerender } = render(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={1} />
      </MemoryRouter>,
    )

    rerender(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={2} />
      </MemoryRouter>,
    )

    // Resolve 2 first
    d2Job.resolve(job({ id: 2, runner: { name: 'runner-2' } }))
    d2Log.resolve([ev({ id: 201, decision: true, message: 'Message from run 2' })])

    await waitFor(() => expect(screen.getByText('runner-2')).toBeInTheDocument())
    expect(screen.getByText('Message from run 2')).toBeInTheDocument()

    // Resolve 1 last
    d1Job.resolve(job({ id: 1, runner: { name: 'runner-1' } }))
    d1Log.resolve([ev({ id: 101, decision: true, message: 'Message from run 1' })])

    // Give microtasks time to run
    await act(async () => {})

    expect(screen.getByText('runner-2')).toBeInTheDocument()
    expect(screen.queryByText('runner-1')).not.toBeInTheDocument()
    expect(screen.queryByText('Message from run 1')).not.toBeInTheDocument()
  })

  it('Copy log', async () => {
    const copySpy = vi.spyOn(copyModule, 'copyText').mockResolvedValue(true)
    const j = job({
      id: 12,
      log: [],
    })

    const { unmount: unmount1 } = showRun(j)
    await waitFor(() => expect(entries()).toBeInTheDocument())

    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })

    const copyBtn = screen.getByRole('button', { name: 'Copy log' })
    fireEvent.click(copyBtn)

    await act(async () => {})

    expect(copySpy).toHaveBeenCalledTimes(1)
    const copiedText = copySpy.mock.calls[0][0]
    expect(copiedText).toMatch(/^Run #12, Draft/)

    const status = screen.getByRole('status')
    expect(status).toHaveTextContent('Copied')

    act(() => {
      vi.advanceTimersByTime(3000)
    })
    expect(screen.queryByRole('status')).not.toBeInTheDocument()

    // Failure case: copyText resolves false
    copySpy.mockResolvedValueOnce(false)
    fireEvent.click(copyBtn)
    await act(async () => {})
    expect(screen.getByRole('status')).toHaveTextContent('Could not copy the log.')

    // Clean up first run
    unmount1()

    // Clean unmount clears timers
    const { unmount: unmount2 } = render(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={12} />
      </MemoryRouter>,
    )
    await act(async () => {})
    const btn = screen.getByRole('button', { name: 'Copy log' })
    fireEvent.click(btn)
    await act(async () => {})
    unmount2()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('the strip and the bar stay outside the scroll region', async () => {
    const j = job({ id: 30, log: [] })
    const events = Array.from({ length: 5000 }, (_, i) =>
      ev({ id: i + 1, message: `Event ${i + 1}` }),
    )

    showRun(j, events)
    await waitFor(() => expect(entries()).toBeInTheDocument())

    const scrollRegion = entries()
    expect(scrollRegion).toHaveAttribute('tabindex', '0')
    expect(scrollRegion.querySelector('button[type="button"]')).toBeNull()
    expect(scrollRegion).not.toHaveTextContent('Started')

    // Switch to Verbose: of 5,000 events the newest 500 render, the rest behind a button
    fireEvent.click(screen.getByRole('button', { name: 'Verbose' }))
    const items = scrollRegion.querySelectorAll('li')
    expect(items.length).toBe(500)
    expect(screen.getByRole('button', { name: 'Show 500 earlier (4500 not shown)' })).toBeInTheDocument()
  })

  it('keeps the previous run on screen, busy, until the next one arrives', async () => {
    const j1 = job({ id: 1, runner: { name: 'runner-one' }, finished_at: localIso(9, 24, 13, 0) })
    const j2 = job({ id: 2, runner: { name: 'runner-two' }, finished_at: localIso(9, 24, 13, 0) })
    const next = deferred<JobOut>()
    vi.spyOn(api, 'getJob').mockImplementation((_, id) => (id === 1 ? Promise.resolve(j1) : next.promise))
    vi.spyOn(api, 'getJobLog').mockResolvedValue([ev({ id: 1 })])
    const view = render(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={1} />
      </MemoryRouter>,
    )
    expect(await screen.findByText('runner-one')).toBeInTheDocument()

    view.rerender(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={2} />
      </MemoryRouter>,
    )
    expect(screen.getByText('runner-one')).toBeInTheDocument()
    expect(screen.queryByText('Loading the run.')).toBeNull()
    expect(screen.getByRole('region', { name: 'Run detail' })).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('button', { name: 'Refresh' })).toBeDisabled()

    await act(async () => next.resolve(j2))
    expect(await screen.findByText('runner-two')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Run detail' })).toHaveAttribute('aria-busy', 'false')
    expect(screen.getByRole('button', { name: 'Refresh' })).toBeEnabled()
  })

  it('the view picked on one run does not stay on the next', async () => {
    const j1 = job({ id: 1, finished_at: localIso(9, 24, 13, 0) })
    const j2 = job({ id: 2, finished_at: localIso(9, 24, 13, 0) })
    vi.spyOn(api, 'getJob').mockImplementation((_, id) => Promise.resolve(id === 1 ? j1 : j2))
    vi.spyOn(api, 'getJobLog').mockResolvedValue([ev({ id: 1 })])
    const render2 = (runId: number) => (
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <RunDetail slug="s" runId={runId} />
      </MemoryRouter>
    )
    const view = render(render2(1))
    fireEvent.click(await screen.findByRole('button', { name: 'Verbose' }))
    expect(screen.getByRole('button', { name: 'Verbose' })).toHaveAttribute('aria-pressed', 'true')
    view.rerender(render2(2))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Decisions' })).toHaveAttribute('aria-pressed', 'true'))
  })
})
