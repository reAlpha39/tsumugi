import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import { freezeNow } from '../test/clock'
import { deferred } from '../test/deferred'
import { job, runItem } from '../test/factories'
import type { JobOut, RunListItem } from '../types'
import { LogsPage } from './LogsPage'

describe('LogsPage', () => {
  beforeEach(() => {
    freezeNow()
    vi.spyOn(api, 'getJobLog').mockResolvedValue([])
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  function mockRuns(runs: RunListItem[]) {
    return vi.spyOn(api, 'listJobs').mockResolvedValue({ items: runs, total: runs.length })
  }

  function mockJob(fn?: (slug: string, id: number) => JobOut) {
    return vi.spyOn(api, 'getJob').mockImplementation((slug, id) => {
      const res = fn ? fn(slug, id) : job({ id, runner: { name: `runner-${id}` } })
      return Promise.resolve(res)
    })
  }

  const renderPage = (slug = 's', entry = '/p/s/logs') =>
    render(
      <MemoryRouter initialEntries={[entry]}>
        <LogsPage slug={slug} />
      </MemoryRouter>,
    )

  it('the chips count the runs by status', async () => {
    mockRuns([
      runItem({ id: 5, status: 'running' }),
      runItem({ id: 4, status: 'done' }),
      runItem({ id: 3, status: 'done' }),
      runItem({ id: 2, status: 'done_with_errors' }),
      runItem({ id: 1, status: 'failed' }),
    ])
    mockJob()

    renderPage()

    await waitFor(() => {
      expect(within(screen.getByRole('group', { name: 'Filter by status' })).getByRole('button', { name: /^All 5/ })).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /^Finished 2/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Had failures 1/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Stopped 0/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Failed 1/ })).toBeInTheDocument()
  })

  it('?run= selects that run', async () => {
    mockRuns([runItem({ id: 8 }), runItem({ id: 7 }), runItem({ id: 6 })])
    const getJobSpy = mockJob()
    renderPage('s', '/p/s/logs?run=7')
    await waitFor(() => expect(getJobSpy).toHaveBeenCalledWith('s', 7))
    expect(getJobSpy).not.toHaveBeenCalledWith('s', 8)
  })

  it('?run= naming no listed run selects the newest', async () => {
    mockRuns([runItem({ id: 8 }), runItem({ id: 7 })])
    const getJobSpy = mockJob()
    renderPage('s', '/p/s/logs?run=999')
    await waitFor(() => expect(getJobSpy).toHaveBeenCalledWith('s', 8))
  })

  it('the newest run is selected and its detail loaded', async () => {
    mockRuns([
      runItem({ id: 7, status: 'done' }),
      runItem({ id: 6, status: 'done' }),
    ])
    const getJobSpy = mockJob((_, id) => job({ id, runner: { name: `gemini-${id}` } }))

    renderPage()

    await waitFor(() => {
      expect(getJobSpy).toHaveBeenCalledWith('s', 7)
    })
    const rows = screen.getAllByRole('button', { name: /Draft, 1 file/ })
    expect(rows[0]).toHaveAttribute('aria-current', 'true')
    expect(await screen.findByText('gemini-7')).toBeInTheDocument()
  })

  it('the default view follows the failures', async () => {
    mockRuns([runItem({ id: 7, status: 'done_with_errors' })])
    mockJob((_, id) =>
      job({
        id,
        runner: { name: 'agy-gemini' },
        log: [{ line_ids: [1], error: 'chunk timeout' }],
      }),
    )

    const { unmount } = renderPage()
    await waitFor(() => {
      const failuresTab = screen.getByRole('button', { name: 'Failures' })
      expect(failuresTab).toHaveAttribute('aria-pressed', 'true')
    })
    expect(screen.getByText('chunk timeout')).toBeInTheDocument()
    unmount()

    // Now a job without failures defaults to Decisions
    mockRuns([runItem({ id: 8, status: 'done' })])
    mockJob((_, id) =>
      job({
        id,
        runner: { name: 'agy-gemini' },
        log: [],
      }),
    )

    renderPage()
    await waitFor(() => {
      const decisionsTab = screen.getByRole('button', { name: 'Decisions' })
      expect(decisionsTab).toHaveAttribute('aria-pressed', 'true')
    })
  })

  it('picking another run loads it and moves the bar', async () => {
    mockRuns([
      runItem({ id: 7, status: 'done' }),
      runItem({ id: 6, status: 'done' }),
    ])
    const getJobSpy = mockJob((_, id) => job({ id, runner: { name: `runner-${id}` } }))

    renderPage()

    await screen.findByText('runner-7')
    expect(getJobSpy).toHaveBeenCalledWith('s', 7)

    const buttons = screen.getAllByRole('button', { name: /Draft, 1 file/ })
    expect(buttons[0]).toHaveAttribute('aria-current', 'true')

    await act(async () => {
      fireEvent.click(buttons[1])
    })

    await screen.findByText('runner-6')
    expect(getJobSpy).toHaveBeenCalledWith('s', 6)
    expect(buttons[1]).toHaveAttribute('aria-current', 'true')
    expect(buttons[0]).not.toHaveAttribute('aria-current')
  })

  it('says it is loading the first run only when the wait is long', async () => {
    mockRuns([runItem({ id: 7, status: 'done' })])
    vi.spyOn(api, 'getJob').mockReturnValue(deferred<JobOut>().promise)
    renderPage()
    expect(await screen.findByText('Loading the run.')).toHaveClass('shown-late')
  })

  it('picking another run keeps the shown run, busy, until the next one has loaded', async () => {
    mockRuns([runItem({ id: 7, status: 'done' }), runItem({ id: 6, status: 'done' })])
    const slow = deferred<JobOut>()
    vi.spyOn(api, 'getJob').mockImplementation((_, id) =>
      id === 7 ? Promise.resolve(job({ id, runner: { name: 'runner-7' } })) : slow.promise,
    )
    renderPage()
    await screen.findByText('runner-7')

    fireEvent.click(screen.getAllByRole('button', { name: /Draft, 1 file/ })[1])
    expect(screen.getByText('runner-7')).toBeInTheDocument()
    expect(screen.queryByText('Loading the run.')).toBeNull()
    expect(screen.getByRole('region', { name: 'Run detail' })).toHaveAttribute('aria-busy', 'true')

    await act(async () => slow.resolve(job({ id: 6, runner: { name: 'runner-6' } })))
    expect(await screen.findByText('runner-6')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Run detail' })).toHaveAttribute('aria-busy', 'false')
  })

  it('a chip keeps the selection when it is still listed, else selects the first', async () => {
    mockRuns([
      runItem({ id: 7, status: 'done' }),
      runItem({ id: 6, status: 'failed' }),
    ])
    mockJob()

    renderPage()
    await screen.findByText('runner-7')

    // Click Finished: selected run 7 is done, so it stays selected
    const filterGroup = screen.getByRole('group', { name: 'Filter by status' })
    await act(async () => {
      fireEvent.click(within(filterGroup).getByRole('button', { name: /^Finished/ }))
    })
    expect(screen.getByText('runner-7')).toBeInTheDocument()

    // Click Failed 1: run 7 is done and not in the list, so run 6 is selected and loaded
    await act(async () => {
      fireEvent.click(within(filterGroup).getByRole('button', { name: /^Failed/ }))
    })
    expect(await screen.findByText('runner-6')).toBeInTheDocument()

    // Click Stopped 0: no runs in list, detail card shows "No run selected." and no job requested
    const getJobSpy = vi.mocked(api.getJob)
    getJobSpy.mockClear()

    await act(async () => {
      fireEvent.click(within(filterGroup).getByRole('button', { name: /^Stopped/ }))
    })
    expect(screen.getByText('No runs with this status.')).toBeInTheDocument()
    expect(screen.getByText('No run selected.')).toBeInTheDocument()
    expect(getJobSpy).not.toHaveBeenCalled()
  })

  it('a running run is listed as Running and only in All', async () => {
    mockRuns([runItem({ id: 5, status: 'running' })])
    mockJob()

    renderPage()

    const runList = await screen.findByRole('region', { name: 'Run list' })
    expect(within(runList).getByText('Running')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Filter by status' })).getByRole('button', { name: /^All 1/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Finished 0/ })).toBeInTheDocument()

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /^Finished/ }))
    })
    expect(screen.getByText('No runs with this status.')).toBeInTheDocument()
  })

  it('Refresh reloads the detail and the list', async () => {
    const listSpy = vi.spyOn(api, 'listJobs')
    listSpy.mockResolvedValueOnce({
      items: [runItem({ id: 7, status: 'running' })],
      total: 1,
    })
    const getJobSpy = vi.spyOn(api, 'getJob')
    getJobSpy.mockResolvedValueOnce(job({ id: 7, status: 'running', runner: { name: 'runner-7' } }))

    renderPage()

    const runList = await screen.findByRole('region', { name: 'Run list' })
    expect(within(runList).getByText('Running')).toBeInTheDocument()

    listSpy.mockResolvedValueOnce({
      items: [runItem({ id: 7, status: 'done' })],
      total: 1,
    })
    getJobSpy.mockResolvedValueOnce(job({ id: 7, status: 'done', runner: { name: 'runner-7' } }))

    const refreshButton = await screen.findByRole('button', { name: 'Refresh' })
    await act(async () => {
      fireEvent.click(refreshButton)
    })

    await waitFor(() => {
      expect(within(runList).getByText('Finished')).toBeInTheDocument()
    })
    expect(listSpy).toHaveBeenCalledTimes(2)
    expect(getJobSpy).toHaveBeenCalledTimes(2)
  })

  it('a list that fails shows an error and Try again', async () => {
    const listSpy = vi.spyOn(api, 'listJobs').mockRejectedValueOnce(new Error('Network error'))
    mockJob()

    renderPage()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Could not load the runs.')
    expect(screen.getByRole('heading', { name: 'Logs' })).toBeVisible()

    listSpy.mockResolvedValueOnce({
      items: [runItem({ id: 7, status: 'done' })],
      total: 1,
    })

    const tryAgain = screen.getByRole('button', { name: 'Try again' })
    await act(async () => {
      fireEvent.click(tryAgain)
    })

    await screen.findByText('runner-7')

    // Failing reload after rows were read keeps rows and shows note
    listSpy.mockRejectedValueOnce(new Error('Refresh failed'))
    const refreshButton = await screen.findByRole('button', { name: 'Refresh' })
    await act(async () => {
      fireEvent.click(refreshButton)
    })

    await screen.findByText('Could not refresh the list.')
    expect(screen.getByText('runner-7')).toBeInTheDocument()
  })

  it('a project with no runs shows the empty state', async () => {
    mockRuns([])
    mockJob()

    renderPage()

    await screen.findByText('No runs yet.')
    const link = screen.getByRole('link', { name: 'Go to Pipeline' })
    expect(link).toHaveAttribute('href', '/p/s/pipeline')
    expect(screen.queryByRole('region', { name: 'Filter by status' })).toBeNull()
  })

  it('a slower reply for the previously selected run does not show', async () => {
    mockRuns([
      runItem({ id: 7, status: 'done' }),
      runItem({ id: 6, status: 'done' }),
    ])

    const def7 = deferred<JobOut>()
    const def6 = deferred<JobOut>()

    vi.spyOn(api, 'getJob').mockImplementation((_, id) => {
      if (id === 7) return def7.promise
      if (id === 6) return def6.promise
      return Promise.resolve(job({ id }))
    })

    renderPage()

    // Row 7 is selected first; while getJob(7) is in-flight, click row 6
    const buttons = await screen.findAllByRole('button', { name: /Draft, 1 file/ })
    await act(async () => {
      fireEvent.click(buttons[1])
    })

    // Resolve 6 first, then 7
    await act(async () => {
      def6.resolve(job({ id: 6, runner: { name: 'runner-B' } }))
    })
    await screen.findByText('runner-B')

    await act(async () => {
      def7.resolve(job({ id: 7, runner: { name: 'runner-A' } }))
    })

    expect(screen.getByText('runner-B')).toBeInTheDocument()
    expect(screen.queryByText('runner-A')).toBeNull()
  })

  it("the same run id under another project shows the new project's run", async () => {
    vi.spyOn(api, 'listJobs').mockImplementation(() =>
      Promise.resolve({
        items: [runItem({ id: 7, status: 'done' })],
        total: 1,
      }),
    )
    const getJobSpy = mockJob((slug, id) => job({ id, runner: { name: `runner-${slug}-${id}` } }))

    const { rerender } = render(
      <MemoryRouter>
        <LogsPage slug="s" />
      </MemoryRouter>,
    )

    await screen.findByText('runner-s-7')
    expect(getJobSpy).toHaveBeenCalledWith('s', 7)

    rerender(
      <MemoryRouter>
        <LogsPage slug="t" />
      </MemoryRouter>,
    )

    await screen.findByText('runner-t-7')
    expect(getJobSpy).toHaveBeenCalledWith('t', 7)
    expect(screen.queryByText('runner-s-7')).toBeNull()
  })
})
