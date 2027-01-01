import { act, render, screen } from '@testing-library/react'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import { RUN_POLL_MS } from '../context'
import * as api from '../services/api'
import { overview } from '../test/factories'
import type { OverviewData, OverviewFile, OverviewRun } from '../types'
import { OverviewPage } from './OverviewPage'

const file = (lines: number, done: number, id = 1): OverviewFile => ({ id, path: `scn/${id}.ks`, lines, done, drafted: 0, triage: 0 })
const live: OverviewRun = {
  id: 1, status: 'running', pausing: false, created_at: '2026-10-31T00:00:00Z', started_at: null, finished_at: null, lines: 0, tokens_in: null, tokens_out: null,
}

const renderPage = (refresh = () => {}) =>
  render(
    <MemoryRouter>
      <Routes>
        <Route element={<Outlet context={{ refresh }} />}>
          <Route path="*" element={<OverviewPage slug="s" />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
const tick = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

afterEach(() => {
  vi.useRealTimers()
})

test('shows the title with the lines done, the scripts and the right column', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview({ files: [file(6, 5), file(4, 3, 2)] }))
  renderPage()
  expect(await screen.findByText('8 of 10 lines done')).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1, name: 'Overview' })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Scripts' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 2, name: 'Waiting for you' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 2, name: 'Last run' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 2, name: 'Usage' })).toBeInTheDocument()
})

test.each([
  { files: [file(1, 1)], text: '1 of 1 line done' },
  { files: [file(9400, 8120)], text: '8,120 of 9,400 lines done' },
])('the title reads $text', async ({ files, text }) => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview({ files }))
  renderPage()
  expect(await screen.findByText(text)).toBeInTheDocument()
})

test('a project without scripts says so and counts no lines', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  renderPage()
  expect(await screen.findByText('No script files yet.')).toBeInTheDocument()
  expect(screen.queryByText(/lines? done/)).not.toBeInTheDocument()
})

test('a failed first read shows only the error under the title', async () => {
  vi.spyOn(api, 'getOverview').mockRejectedValue(new Error('offline'))
  renderPage()
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the overview.')
  expect(screen.queryByRole('heading', { level: 2 })).not.toBeInTheDocument()
})

test('a later failure keeps the page', async () => {
  vi.useFakeTimers()
  vi.spyOn(api, 'getOverview')
    .mockResolvedValueOnce(overview({ last_run: live, files: [file(10, 8)] }))
    .mockRejectedValue(new Error('offline'))
  renderPage()
  await tick(0)
  await tick(RUN_POLL_MS)
  expect(screen.getByText('8 of 10 lines done')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the sidebar is read again only when a number under Waiting for you changes', async () => {
  vi.useFakeTimers()
  const read = (count: number): OverviewData => overview({ last_run: live, waiting: [{ kind: 'triage', count, reason: null }] })
  vi.spyOn(api, 'getOverview')
    .mockResolvedValueOnce(read(2))
    .mockResolvedValueOnce(read(2))
    .mockResolvedValue(read(3))
  const refresh = vi.fn()
  renderPage(refresh)
  await tick(0)
  await tick(RUN_POLL_MS)
  expect(refresh).not.toHaveBeenCalled()
  await tick(RUN_POLL_MS)
  expect(refresh).toHaveBeenCalledTimes(1)
  await tick(RUN_POLL_MS)
  expect(refresh).toHaveBeenCalledTimes(1)
})
