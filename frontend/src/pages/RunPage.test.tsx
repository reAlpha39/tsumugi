import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import * as api from '../services/api'
import { ev, job, project } from '../test/factories'
import type { JobOut } from '../types'
import { RunPage } from './RunPage'

/** One of the popup's checkboxes; null when the popup does not offer it. */
const option = (name: string) => screen.queryByRole('checkbox', { name })
const openPopup = async () => userEvent.click(await screen.findByRole('button', { name: 'Run pipeline' }))
/** Opens the popup, once the project is read, with that option in it. */
async function findOption(name: string): Promise<HTMLElement> {
  await openPopup()
  return screen.findByRole('checkbox', { name })
}
/** Starts the whole game from the popup, opening it first when it is not open. */
async function startRun() {
  if (!screen.queryByRole('dialog')) await openPopup()
  const whole = screen.getByRole('checkbox', { name: 'Whole game' }) as HTMLInputElement
  if (!whole.checked) await userEvent.click(whole)
  await userEvent.click(screen.getByRole('button', { name: 'Run whole game' }))
}

const answer = {
  routes: [],
  route_review: true,
  scripts: [{ id: 1, left: 3, review: 1, polish: 1, both: 2, blocks: false }],
}
beforeEach(() => void vi.spyOn(api, 'getRunRoutes').mockResolvedValue(answer))

/** The In Triage figure on the This run card (the strip no longer shows project totals). */
const inTriage = () => screen.getByText('In Triage').nextElementSibling?.textContent

test('renders live log, files, and independent scroll regions for a running job', async () => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(
    job({
      id: 9,
      status: 'running',
      files: [
        { path: 'a.ks', total: 10, processed: 10 },
        { path: 'b.ks', total: 20, processed: 5 },
      ],
    }),
  )
  vi.spyOn(api, 'getJobLog').mockResolvedValue([
    ev({ id: 1, decision: true, message: 'Kept onigiri untranslated' }),
  ])
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})

  render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )

  expect(await screen.findByRole('heading', { name: 'Live log' })).toBeInTheDocument()
  expect(screen.queryByText('What the agents are doing')).toBeNull()
  expect(screen.getByText('1 of 2 done')).toBeInTheDocument()

  const logRegion = screen.getByRole('region', { name: 'Live log entries' })
  const filesRegion = screen.getByRole('region', { name: 'File list' })

  expect(logRegion).toHaveAttribute('tabindex', '0')
  expect(filesRegion).toHaveAttribute('tabindex', '0')
  expect(logRegion.contains(filesRegion)).toBe(false)
  expect(filesRegion.contains(logRegion)).toBe(false)

  const pauseBtn = screen.getByRole('button', { name: 'Pause' })
  const stopBtn = screen.getByRole('button', { name: 'Stop' })
  const thisRunHeading = screen.getByRole('heading', { name: 'This run' })
  const filesHeading = screen.getByRole('heading', { name: 'Files' })
  const liveLogHeading = screen.getByRole('heading', { name: 'Live log' })

  for (const el of [pauseBtn, stopBtn, thisRunHeading, filesHeading, liveLogHeading]) {
    expect(logRegion.contains(el)).toBe(false)
    expect(filesRegion.contains(el)).toBe(false)
  }
})

test('no run yet shows Not run yet, Run pipeline button and empty files list', async () => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
  const getJobLogSpy = vi.spyOn(api, 'getJobLog')

  render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )

  expect(await screen.findByRole('button', { name: 'Run pipeline' })).toBeInTheDocument()
  expect(screen.getByText('Not run yet')).toBeInTheDocument()
  expect(screen.getByText('No files yet.')).toBeInTheDocument()
  expect(getJobLogSpy).not.toHaveBeenCalled()
})

test('shows the Reference note while proposals are pending and not otherwise', async () => {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 1, status: 'done' }))
  vi.spyOn(api, 'getJobLog').mockResolvedValue([])
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})

  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), pending_proposals: 3 })

  const { unmount } = render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )

  expect(
    await screen.findByText('Reference not reviewed yet: 3 proposals waiting'),
  ).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Review in Reference' })).toHaveAttribute(
    'href',
    '/p/dc5/reference',
  )

  unmount()

  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), pending_proposals: 0 })
  render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )

  expect(await screen.findByText('Finished')).toBeInTheDocument()
  expect(screen.queryByText(/Reference not reviewed yet/i)).toBeNull()
})

describe('live counters while a run is active', () => {
  /** The page inside a shell whose `refresh` the test watches. */
  function renderInShell(refresh: () => void) {
    return render(
      <MemoryRouter>
        <Routes>
          <Route element={<Outlet context={{ refresh }} />}>
            <Route index element={<RunPage slug="dc5" />} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )
  }

  /** A run in `status`; `onJob` is the stream's callback, so a test can finish the run. */
  function runIn(status: JobOut['status']) {
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(
      job({ id: 9, status, finished_at: status === 'done' ? '2026-10-22T00:05:00Z' : null }),
    )
    vi.spyOn(api, 'getJobLog').mockResolvedValue([])
    const stream: { onJob?: (job: JobOut) => void } = {}
    vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => {
      stream.onJob = handlers.onJob
      return () => {}
    })
    return stream
  }

  const totals = (needsYou: number) => project({ accepted: 10, needs_you: needsYou })
  const advance = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))

  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  test.each(['queued', 'running', 'paused'] as const)(
    'while the run is %s the totals and the nav rail are read again every 5 seconds',
    async (status) => {
      runIn(status)
      const read = vi.spyOn(api, 'getProject').mockResolvedValue(totals(2))
      const refresh = vi.fn()
      renderInShell(refresh)
      await advance(0)
      expect(inTriage()).toBe('2')
      const readsAtStart = read.mock.calls.length

      await advance(4_900)
      expect(read).toHaveBeenCalledTimes(readsAtStart)
      expect(refresh).not.toHaveBeenCalled()

      read.mockResolvedValue(totals(5))
      await advance(200)
      expect(read).toHaveBeenCalledTimes(readsAtStart + 1)
      expect(refresh).toHaveBeenCalledTimes(1)
      expect(inTriage()).toBe('5')
    },
  )

  test('a finished run schedules no reads', async () => {
    runIn('done')
    const read = vi.spyOn(api, 'getProject').mockResolvedValue(totals(2))
    const refresh = vi.fn()
    renderInShell(refresh)
    await advance(0)
    const readsAtStart = read.mock.calls.length

    await advance(20_000)
    expect(read).toHaveBeenCalledTimes(readsAtStart)
    expect(refresh).not.toHaveBeenCalled()
  })

  test('the reads stop when the page is left', async () => {
    runIn('running')
    const read = vi.spyOn(api, 'getProject').mockResolvedValue(totals(2))
    const refresh = vi.fn()
    const { unmount } = renderInShell(refresh)
    await advance(0)
    const readsAtUnmount = read.mock.calls.length

    unmount()
    await advance(20_000)
    expect(read).toHaveBeenCalledTimes(readsAtUnmount)
    expect(refresh).not.toHaveBeenCalled()
  })

  test('a failed read keeps the last totals and the next one still runs', async () => {
    runIn('running')
    const read = vi.spyOn(api, 'getProject').mockResolvedValue(totals(2))
    renderInShell(vi.fn())
    await advance(0)
    const readsAtStart = read.mock.calls.length

    read.mockRejectedValue(new api.ApiError(500, null))
    await advance(5_000)
    expect(read).toHaveBeenCalledTimes(readsAtStart + 1)
    expect(inTriage()).toBe('2')

    read.mockResolvedValue(totals(7))
    await advance(5_000)
    expect(inTriage()).toBe('7')
  })

  test('when the run ends the final totals are read and the nav rail is refreshed at once', async () => {
    const stream = runIn('running')
    const read = vi.spyOn(api, 'getProject').mockResolvedValue(totals(2))
    const refresh = vi.fn()
    renderInShell(refresh)
    await advance(0)
    expect(refresh).not.toHaveBeenCalled()

    read.mockResolvedValue(totals(9))
    act(() => stream.onJob?.(job({ id: 9, status: 'done', finished_at: '2026-10-22T00:05:00Z' })))
    await advance(0)
    expect(inTriage()).toBe('9')
    expect(refresh).toHaveBeenCalledTimes(1)

    await advance(20_000)
    expect(refresh).toHaveBeenCalledTimes(1)
  })

  describe('a project read slower than the poll interval', () => {
    /** Time passing as it does in the browser: every state change the ticks make is rendered before the next one. */
    const pass = async (ms: number) => {
      for (let done = 0; done < ms; done += 500) await advance(Math.min(500, ms - done))
    }

    /** Each call to `getProject` waits for the test to answer it. */
    function slowReads() {
      const calls: { slug: string; answer: (project: ReturnType<typeof totals>) => void }[] = []
      vi.spyOn(api, 'getProject').mockImplementation(
        (slug) =>
          new Promise((resolve) => {
            calls.push({ slug, answer: resolve })
          }),
      )
      return calls
    }

    test('is still applied, although a newer read was started before it came back', async () => {
      runIn('running')
      vi.spyOn(api, 'getProject')
        .mockResolvedValueOnce(totals(2))
        .mockImplementation(() => new Promise((resolve) => setTimeout(() => resolve(totals(5)), 6_000)))
      renderInShell(vi.fn())
      await advance(0)
      expect(inTriage()).toBe('2')

      await pass(5_900)
      expect(inTriage()).toBe('2') // the poll started a newer read at 5 s; the first slow one is not back yet
      await pass(200)
      expect(inTriage()).toBe('5')
    })

    test('keeps being applied read after read while every read takes longer than the interval', async () => {
      runIn('running')
      let served = 0
      vi.spyOn(api, 'getProject').mockImplementation(
        () =>
          new Promise((resolve) => {
            const mine = ++served
            setTimeout(() => resolve(totals(mine)), 6_000)
          }),
      )
      renderInShell(vi.fn())
      await advance(0)
      await pass(6_100)
      const first = Number(inTriage())
      await pass(15_000)
      expect(Number(inTriage())).toBeGreaterThan(first)
    })

    test('of two overlapping reads the later request wins, even when the earlier one answers last', async () => {
      runIn('running')
      const calls = slowReads()
      renderInShell(vi.fn())
      await advance(0)
      await pass(10_000)
      expect(calls.length).toBeGreaterThan(2)
      const later = calls.at(-1)!
      const earlier = calls.slice(0, -1)

      await act(async () => later.answer(totals(8)))
      expect(inTriage()).toBe('8')
      await act(async () => earlier.forEach((call) => call.answer(totals(3))))
      expect(inTriage()).toBe('8')
    })

    test('of two overlapping reads the earlier one is shown when it answers first, then the later one replaces it', async () => {
      runIn('running')
      const calls = slowReads()
      renderInShell(vi.fn())
      await advance(0)
      await pass(10_000)
      const later = calls.at(-1)!

      await act(async () => calls[0].answer(totals(3)))
      expect(inTriage()).toBe('3')
      await act(async () => later.answer(totals(8)))
      expect(inTriage()).toBe('8')
    })

    test('after a change of project, reads slower than the interval are still applied', async () => {
      runIn('running')
      let served = 0
      vi.spyOn(api, 'getProject').mockImplementation(
        () =>
          new Promise((resolve) => {
            const mine = ++served
            setTimeout(() => resolve(totals(mine)), 7_000)
          }),
      )
      const view = renderInShell(vi.fn())
      await advance(0)
      view.rerender(
        <MemoryRouter>
          <Routes>
            <Route element={<Outlet context={{ refresh: vi.fn() }} />}>
              <Route index element={<RunPage slug="other" />} />
            </Route>
          </Routes>
        </MemoryRouter>,
      )
      await advance(0)
      await pass(7_100)
      const first = Number(inTriage())
      await pass(15_000)
      expect(Number(inTriage())).toBeGreaterThan(first)
    })

    test('after a change of project, an answer for the old project is never shown', async () => {
      runIn('running')
      const calls = slowReads()
      const view = renderInShell(vi.fn())
      await advance(0)
      const oldProject = calls.filter((call) => call.slug === 'dc5')
      expect(oldProject.length).toBeGreaterThan(0)

      view.rerender(
        <MemoryRouter>
          <Routes>
            <Route element={<Outlet context={{ refresh: vi.fn() }} />}>
              <Route index element={<RunPage slug="other" />} />
            </Route>
          </Routes>
        </MemoryRouter>,
      )
      await advance(0)
      const other = calls.filter((call) => call.slug === 'other')
      expect(other.length).toBeGreaterThan(0)

      // An answer for the old project that comes first is not shown, and one that comes after the new one does not replace it.
      await act(async () => oldProject[0].answer(totals(99)))
      expect(inTriage()).not.toBe('99')
      await act(async () => other.at(-1)!.answer(totals(4)))
      expect(inTriage()).toBe('4')
      await act(async () => oldProject.slice(1).forEach((call) => call.answer(totals(77))))
      expect(inTriage()).toBe('4')
    })
  })
})

test('shows review-accepted option when project has review runner and hides it without one', async () => {
  vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
  vi.spyOn(api, 'getProject').mockResolvedValue({
    ...project(),
    stage_runners: { review: 'local' },
  })

  const { unmount } = render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )

  expect(
    await findOption('Review accepted lines'),
  ).toBeInTheDocument()

  unmount()

  vi.spyOn(api, 'getProject').mockResolvedValue({
    ...project(),
    stage_runners: {},
  })

  render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )

  await openPopup()
  expect(option('Review accepted lines')).toBeNull()
})

test('a run started for ticked routes takes the scripts of those routes and no others', async () => {
  vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const counted = { left: 3, review: 0, polish: 0, both: 0, blocks: false }
  vi.spyOn(api, 'getRunRoutes').mockResolvedValue({
    routes: [{ name: 'Aki', before: [], scripts: [2, 3] }, { name: 'Haru', before: [], scripts: [4] }],
    route_review: true,
    scripts: [1, 2, 3, 4].map((id) => ({ ...counted, id })),
  })
  const runPipeline = vi.spyOn(api, 'runPipeline').mockResolvedValue({ id: 4 })
  render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )

  await userEvent.click(await findOption('Aki'))
  await userEvent.click(screen.getByRole('button', { name: 'Run 1 route' }))

  expect(runPipeline).toHaveBeenCalledExactlyOnceWith('dc5', { file_ids: [2, 3] }, { review_accepted: false, fluency_accepted: false })
})

describe('the review-accepted option and what Run pipeline sends', () => {
  const LABEL = 'Review accepted lines'

  /** A project with no run yet whose first read has these runners; `runPipeline` answers run 4. */
  function noRunYet(review: string | undefined, fluency?: string) {
    vi.spyOn(api, 'getProject').mockResolvedValue({
      ...project(),
      stage_runners: {
        ...(review === undefined ? {} : { review }),
        ...(fluency === undefined ? {} : { fluency }),
      },
    })
    vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
    vi.spyOn(api, 'getJobLog').mockResolvedValue([])
    const stream: { onJob?: (job: JobOut) => void } = {}
    vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => {
      stream.onJob = handlers.onJob
      return () => {}
    })
    return { run: vi.spyOn(api, 'runPipeline').mockResolvedValue({ id: 4 }), stream }
  }

  const renderPage = () =>
    render(
      <MemoryRouter>
        <RunPage slug="dc5" />
      </MemoryRouter>,
    )

  test('a ticked box sends review_accepted true', async () => {
    const { run } = noRunYet('local')
    renderPage()
    await userEvent.click(await findOption(LABEL))
    await startRun()
    expect(run).toHaveBeenCalledWith('dc5', {}, { review_accepted: true, fluency_accepted: false })
  })

  test('an unticked box sends review_accepted false', async () => {
    const { run } = noRunYet('local')
    renderPage()
    await findOption(LABEL)
    await startRun()
    expect(run).toHaveBeenCalledWith('dc5', {}, { review_accepted: false, fluency_accepted: false })
  })

  test('without a review runner there is no box and review_accepted is false', async () => {
    const { run } = noRunYet(undefined)
    renderPage()
    await openPopup()
    expect(option(LABEL)).toBeNull()
    await startRun()
    expect(run).toHaveBeenCalledWith('dc5', {}, { review_accepted: false, fluency_accepted: false })
  })

  test.each([
    ['an empty runner name', ''],
    ['a runner name of spaces', '   '],
  ])('%s shows no box', async (_name, review) => {
    noRunYet(review)
    renderPage()
    await openPopup()
    expect(option(LABEL)).toBeNull()
  })

  test('a project read without a review runner hides the box again', async () => {
    const { stream } = noRunYet('local')
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
    renderPage()
    await screen.findByRole('button', { name: 'Pause' })

    vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), stage_runners: {} })
    act(() => stream.onJob?.(job({ id: 9, status: 'done', finished_at: '2026-10-22T00:05:00Z' })))
    await openPopup()
    await waitFor(() => expect(option(LABEL)).toBeNull())
  })

  test('the box is unchecked again after the run it started has ended, and the next start sends false', async () => {
    const { run, stream } = noRunYet('local')
    // No run at load; the read after the start finds run 4 live.
    vi.spyOn(api, 'getLatestJob')
      .mockRejectedValueOnce(new api.ApiError(404, null))
      .mockResolvedValue(job({ id: 4, status: 'running' }))
    renderPage()
    await userEvent.click(await findOption(LABEL))
    await startRun()
    expect(run).toHaveBeenLastCalledWith('dc5', {}, { review_accepted: true, fluency_accepted: false })

    await screen.findByRole('button', { name: 'Pause' })
    expect(option(LABEL)).toBeNull()
    act(() => stream.onJob?.(job({ id: 4, status: 'done', finished_at: '2026-10-22T00:05:00Z' })))

    expect(await findOption(LABEL)).not.toBeChecked()
    await startRun()
    expect(run).toHaveBeenLastCalledWith('dc5', {}, { review_accepted: false, fluency_accepted: false })
  })
})

describe('the polish-accepted option and what Run pipeline sends', () => {
  const REVIEW = 'Review accepted lines'
  const POLISH = 'Polish accepted lines'

  function noRunYet(review: string | undefined, fluency: string | undefined) {
    vi.spyOn(api, 'getProject').mockResolvedValue({
      ...project(),
      stage_runners: {
        ...(review === undefined ? {} : { review }),
        ...(fluency === undefined ? {} : { fluency }),
      },
    })
    vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
    vi.spyOn(api, 'getJobLog').mockResolvedValue([])
    const stream: { onJob?: (job: JobOut) => void } = {}
    vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => {
      stream.onJob = handlers.onJob
      return () => {}
    })
    return { run: vi.spyOn(api, 'runPipeline').mockResolvedValue({ id: 4 }), stream }
  }

  const renderPage = () =>
    render(
      <MemoryRouter>
        <RunPage slug="dc5" />
      </MemoryRouter>,
    )

  test('a ticked box sends fluency_accepted true and leaves review_accepted false', async () => {
    const { run } = noRunYet('local', 'local')
    renderPage()
    await userEvent.click(await findOption(POLISH))
    await startRun()
    expect(run).toHaveBeenCalledWith('dc5', {}, { review_accepted: false, fluency_accepted: true })
  })

  test('both boxes ticked send both options', async () => {
    const { run } = noRunYet('local', 'local')
    renderPage()
    await userEvent.click(await findOption(REVIEW))
    await userEvent.click(option(POLISH)!)
    await startRun()
    expect(run).toHaveBeenCalledWith('dc5', {}, { review_accepted: true, fluency_accepted: true })
  })

  test('an unticked box sends fluency_accepted false', async () => {
    const { run } = noRunYet(undefined, 'local')
    renderPage()
    await findOption(POLISH)
    await startRun()
    expect(run).toHaveBeenCalledWith('dc5', {}, { review_accepted: false, fluency_accepted: false })
  })

  test('without a fluency runner there is no box and fluency_accepted is false', async () => {
    const { run } = noRunYet('local', undefined)
    renderPage()
    await openPopup()
    expect(option(POLISH)).toBeNull()
    expect(option(REVIEW)!).toBeInTheDocument()
    await startRun()
    expect(run).toHaveBeenCalledWith('dc5', {}, { review_accepted: false, fluency_accepted: false })
  })

  test.each([
    ['an empty runner name', ''],
    ['a runner name of spaces', '   '],
  ])('%s shows no box', async (_name, fluency) => {
    noRunYet('local', fluency)
    renderPage()
    await openPopup()
    expect(option(POLISH)).toBeNull()
  })

  test('a project read without a fluency runner hides the box and clears a ticked one', async () => {
    const { stream } = noRunYet('local', 'local')
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
    renderPage()
    await screen.findByRole('button', { name: 'Pause' })

    vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), stage_runners: { review: 'local' } })
    act(() => stream.onJob?.(job({ id: 9, status: 'done', finished_at: '2026-10-22T00:05:00Z' })))
    await openPopup()
    await waitFor(() => expect(option(POLISH)).toBeNull())
    expect(option(REVIEW)!).toBeInTheDocument()
  })

  test('the box is unchecked again after the run it started has ended, and the next start sends false', async () => {
    const { run, stream } = noRunYet(undefined, 'local')
    vi.spyOn(api, 'getLatestJob')
      .mockRejectedValueOnce(new api.ApiError(404, null))
      .mockResolvedValue(job({ id: 4, status: 'running' }))
    renderPage()
    await userEvent.click(await findOption(POLISH))
    await startRun()
    expect(run).toHaveBeenLastCalledWith('dc5', {}, { review_accepted: false, fluency_accepted: true })

    await screen.findByRole('button', { name: 'Pause' })
    expect(option(POLISH)).toBeNull()
    act(() => stream.onJob?.(job({ id: 4, status: 'done', finished_at: '2026-10-22T00:05:00Z' })))

    expect(await findOption(POLISH)).not.toBeChecked()
    await startRun()
    expect(run).toHaveBeenLastCalledWith('dc5', {}, { review_accepted: false, fluency_accepted: false })
  })
})

describe('on a phone', () => {
  const phoneJob = () => {
    vi.spyOn(api, 'getProject').mockResolvedValue(project())
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
    vi.spyOn(api, 'getJobLog').mockResolvedValue([ev({ id: 1, kind: 'failed', decision: true, message: 'boom' })])
    vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
    render(
      <MemoryRouter>
        <RunPage slug="dc5" />
      </MemoryRouter>,
    )
  }
  const logCard = () => screen.getByRole('region', { name: 'Live log' })
  const aside = () => screen.getByRole('region', { name: 'This run' }).closest('aside')!

  test('the switch shows one view at a time', async () => {
    phoneJob()
    const logButton = await screen.findByRole('button', { name: 'Live log 1 failed' })
    expect(logButton).toHaveAttribute('aria-pressed', 'true')
    expect(logCard()).not.toHaveClass('max-[720px]:hidden')
    expect(aside()).toHaveClass('max-[720px]:hidden')
    await userEvent.click(screen.getByRole('button', { name: 'This run' }))
    expect(logCard()).toHaveClass('max-[720px]:hidden')
    expect(aside()).not.toHaveClass('max-[720px]:hidden')
  })

  test('the phone hides are phone-only', async () => {
    phoneJob()
    await screen.findByRole('button', { name: 'Live log 1 failed' })
    for (const view of ['Live log 1 failed', 'This run']) {
      await userEvent.click(screen.getByRole('button', { name: view }))
      expect(logCard()).not.toHaveClass('hidden')
      expect(aside()).not.toHaveClass('hidden')
    }
  })

  test('the strip is hidden on a phone and the status card shown', async () => {
    phoneJob()
    const status = await screen.findByRole('region', { name: 'Run status' })
    expect(status).toHaveClass('hidden', 'max-[720px]:flex')
  })
})

test('the header and status show before the log history arrives, with no false "nothing yet"', async () => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
  let release: (events: ReturnType<typeof ev>[]) => void = () => {}
  vi.spyOn(api, 'getJobLog').mockReturnValue(new Promise((resolve) => (release = resolve)))
  vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )
  expect(await screen.findByRole('button', { name: 'Pause' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Live log' })).toBeInTheDocument()
  expect(screen.queryByText(/No decisions yet/)).toBeNull()
  await act(async () => release([]))
  expect(await screen.findByText(/No decisions yet/)).toBeInTheDocument()
})
