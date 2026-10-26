import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import * as api from '../services/api'
import { ev, job, project } from '../test/factories'
import { RunPage } from './RunPage'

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

test('shows the Setup note while proposals are pending and not otherwise', async () => {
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
    await screen.findByText('Setup not reviewed yet: 3 proposals waiting'),
  ).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Review in Setup' })).toHaveAttribute(
    'href',
    '/p/dc5/setup',
  )

  unmount()

  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), pending_proposals: 0 })
  render(
    <MemoryRouter>
      <RunPage slug="dc5" />
    </MemoryRouter>,
  )

  expect(await screen.findByText('Finished')).toBeInTheDocument()
  expect(screen.queryByText(/Setup not reviewed yet/i)).toBeNull()
})

