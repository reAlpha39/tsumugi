import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ApiError } from '../../services/api'
import { job } from '../../test/factories'
import { RunHeader } from './RunHeader'

test('header buttons follow job state', async () => {
  const handlers = { onStart: vi.fn(), onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() }
  const { rerender } = render(<RunHeader job={null} {...handlers} />)
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(handlers.onStart).toHaveBeenCalled()
  rerender(<RunHeader job={job({ status: 'running' })} {...handlers} />)
  await userEvent.click(screen.getByRole('button', { name: 'Pause' }))
  expect(handlers.onPause).toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Stop' })).toBeInTheDocument()
  rerender(<RunHeader job={job({ status: 'paused' })} {...handlers} />)
  expect(screen.getByRole('button', { name: 'Resume' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Run pipeline' })).toBeNull()
  rerender(<RunHeader job={job({ status: 'cancelled', finished_at: null })} {...handlers} />)
  expect(screen.getByText('Stopping after the current chunk')).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
  rerender(<RunHeader job={job({ status: 'cancelled', finished_at: '2026-10-22T00:01:00Z' })} {...handlers} />)
  expect(screen.getByRole('button', { name: 'Run pipeline' })).toBeInTheDocument()
})

test('a 409 from Run pipeline explains what to do', async () => {
  const onStart = vi
    .fn()
    .mockRejectedValueOnce(new ApiError(409, { detail: 'no draft runner' }))
    .mockRejectedValueOnce(new ApiError(409, { detail: 'a run is already active' }))
  render(<RunHeader job={null} onStart={onStart} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(await screen.findByText('Choose a draft runner in Settings first.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(await screen.findByText('A run is already active.')).toBeInTheDocument()
})

test('a refused pause shows the backend detail', async () => {
  const onPause = vi.fn().mockRejectedValue(new ApiError(409, { detail: 'cannot pause a job that is done' }))
  render(
    <RunHeader job={job({ status: 'running' })} onStart={vi.fn()} onPause={onPause} onResume={vi.fn()} onStop={vi.fn()} />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Pause' }))
  expect(await screen.findByText('cannot pause a job that is done')).toBeInTheDocument()
})

test('title shows elapsed time from start to finish', () => {
  const finished = job({
    status: 'done',
    started_at: '2026-10-22T00:00:00Z',
    finished_at: '2026-10-22T00:04:12Z',
  })
  render(<RunHeader job={finished} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
  expect(screen.getByText('Finished')).toBeInTheDocument()
  expect(screen.getByText(/^4 min 12 s, started \d\d:\d\d$/)).toBeInTheDocument()
})

const TONES = ['bg-indigo-tint', 'bg-ochre-tint', 'bg-crimson-tint', 'bg-moss-tint', 'bg-paper'] as const

test.each([
  [job({ status: 'running', stage: 'draft' }), 'Running, draft stage', 'bg-indigo-tint'],
  [job({ status: 'paused' }), 'Paused', 'bg-ochre-tint'],
  [job({ status: 'cancelled', finished_at: '2026-10-22T00:01:00Z' }), 'Stopped', 'bg-paper'],
  [job({ status: 'failed' }), 'Failed', 'bg-crimson-tint'],
  [job({ status: 'done' }), 'Finished', 'bg-moss-tint'],
  [null, 'Not run yet', 'bg-paper'],
])('status pill shows correct tone class for state', (j, word, toneClass) => {
  render(
    <RunHeader
      job={j}
      onStart={vi.fn()}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  const pill = screen.getByText(word).closest('.rounded-full')
  expect(pill).toHaveClass(toneClass)
  for (const other of TONES) {
    if (other !== toneClass) {
      expect(pill).not.toHaveClass(other)
    }
  }
})

test('a run that finished with errors says so, with the warning shape', () => {
  const finished = job({ status: 'done_with_errors', finished_at: '2026-10-22T00:04:12Z' })
  render(<RunHeader job={finished} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
  const state = screen.getByText('Finished with errors')
  expect(state.querySelector('svg')).toBeInTheDocument()
  expect(state.querySelector('.rounded-full')).toBeNull()
  expect(state.closest('.rounded-full')).toHaveClass('bg-ochre-tint')
})

test('header word is "Running, review stage" while Review is current and "Running, auto-fix stage" for Auto-fix', () => {
  const reviewJob = job({
    status: 'running',
    stages: [
      { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
      { key: 'review', label: 'Review', state: 'current', done: 3, total: 10 },
    ],
  })
  const { rerender } = render(
    <RunHeader job={reviewJob} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />,
  )
  expect(screen.getByText('Running, review stage')).toBeInTheDocument()

  const autofixJob = job({
    status: 'running',
    stages: [
      { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
      { key: 'autofix', label: 'Auto-fix', state: 'current', done: 1, total: 2 },
    ],
  })
  rerender(
    <RunHeader job={autofixJob} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />,
  )
  expect(screen.getByText('Running, auto-fix stage')).toBeInTheDocument()
})

test('header falls back to job.stage when stages is empty', () => {
  const draftJob = job({
    status: 'running',
    stage: 'draft',
    stages: [],
  })
  render(
    <RunHeader job={draftJob} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />,
  )
  expect(screen.getByText('Running, draft stage')).toBeInTheDocument()
})
