import { beforeEach } from 'vitest'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { job } from '../../test/factories'
import type { JobOut } from '../../types'
import { RunHeader } from './RunHeader'
import { findToast, mountToaster, toastTone } from '../../test/toast'

const count = { left: 3, review: 1, polish: 1, both: 2, blocks: false }
const answer = { routes: [{ name: 'Aki', before: [], scripts: [1] }], route_review: true, scripts: [{ id: 1, ...count }] }
beforeEach(() => void vi.spyOn(api, 'getRunRoutes').mockResolvedValue(answer))

const NONE = { review_accepted: false, fluency_accepted: false }
const box = (name: string) => screen.getByRole('checkbox', { name })
/** Opens the popup, ticks the whole game and starts it. */
async function startWholeGame() {
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  await userEvent.click(box('Whole game'))
  await userEvent.click(screen.getByRole('button', { name: 'Run whole game' }))
}
const pressRunAgain = () => userEvent.click(screen.getByRole('button', { name: 'Run whole game' }))

test('header buttons follow job state', async () => {
  const handlers = { reviewReady: false, fluencyReady: false, onStart: vi.fn(), onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() }
  const { rerender, container } = render(<RunHeader slug="s" job={null} {...handlers} />)
  await startWholeGame()
  expect(handlers.onStart).toHaveBeenCalledWith({}, NONE)
  rerender(<RunHeader slug="s" job={job({ status: 'running' })} {...handlers} />)
  await userEvent.click(screen.getByRole('button', { name: 'Pause' }))
  expect(handlers.onPause).toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Stop' })).toBeInTheDocument()
  rerender(<RunHeader slug="s" job={job({ status: 'paused' })} {...handlers} />)
  expect(screen.getByRole('button', { name: 'Resume' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Run pipeline' })).toBeNull()
  rerender(<RunHeader slug="s" job={job({ status: 'cancelled', finished_at: null })} {...handlers} />)
  expect(within(container).getAllByRole('button').map((b) => b.textContent)).toEqual(['Stopping'])
  expect(screen.getByRole('button', { name: 'Stopping' })).toBeDisabled()
  rerender(<RunHeader slug="s" job={job({ status: 'cancelled', finished_at: '2026-10-22T00:01:00Z' })} {...handlers} />)
  expect(screen.getByRole('button', { name: 'Run pipeline' })).toBeInTheDocument()
})

test.each([
  [null, 'Run pipeline', 'Run started.'],
  [job({ status: 'paused' }), 'Resume', 'Run resumed.'],
  [job({ status: 'running' }), 'Pause', 'Pausing the run.'],
  [job({ status: 'running' }), 'Stop', 'Stopping the run.'],
] as [JobOut | null, string, string][])('%#: %s says what is under way once the server took it', async (shown, name, text) => {
  let answer = () => {}
  const handler = vi.fn(() => new Promise<void>((resolve) => (answer = resolve)))
  render(<RunHeader slug="s" job={shown} reviewReady={false} fluencyReady={false} onStart={handler} onPause={handler} onResume={handler} onStop={handler} />)
  if (name === 'Run pipeline') await startWholeGame()
  else await userEvent.click(screen.getByRole('button', { name }))
  expect(screen.queryByText(text)).toBeNull()
  await act(async () => answer())
  expect(await findToast()).toHaveTextContent(text)
  expect(toastTone()).toBe('info')
})

test('a 409 from Run pipeline explains what to do', async () => {
  const onStart = vi
    .fn()
    .mockRejectedValueOnce(new ApiError(409, { detail: 'no draft runner' }))
    .mockRejectedValueOnce(new ApiError(409, { detail: 'a run is already active' }))
  render(<RunHeader slug="s" job={null} reviewReady={false} fluencyReady={false} onStart={onStart} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
  await startWholeGame()
  expect(await screen.findByText('Choose a draft runner in Settings first.')).toBeInTheDocument()
  await pressRunAgain()
  expect(await screen.findByText('A run is already active.')).toBeInTheDocument()
})

test('a refused pause shows the backend detail', async () => {
  const onPause = vi.fn().mockRejectedValue(new ApiError(409, { detail: 'cannot pause a job that is done' }))
  render(
    <RunHeader slug="s" job={job({ status: 'running' })} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={onPause} onResume={vi.fn()} onStop={vi.fn()} />,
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
  render(<RunHeader slug="s" job={finished} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
  expect(screen.getByText('Finished')).toBeInTheDocument()
  expect(screen.getByText(/^4 min 12 s, started \d\d:\d\d$/)).toBeInTheDocument()
})

const TONES = ['bg-indigo-tint', 'bg-ochre-tint', 'bg-crimson-tint', 'bg-moss-tint', 'bg-paper'] as const

test.each([
  [job({ status: 'running', stage: 'draft' }), 'Running', 'bg-indigo-tint'],
  [job({ status: 'paused' }), 'Paused', 'bg-ochre-tint'],
  [job({ status: 'cancelled', finished_at: '2026-10-22T00:01:00Z' }), 'Stopped', 'bg-paper'],
  [job({ status: 'failed' }), 'Failed', 'bg-crimson-tint'],
  [job({ status: 'done' }), 'Finished', 'bg-moss-tint'],
  [null, 'Not run yet', 'bg-paper'],
])('status pill shows correct tone class for state', (j, word, toneClass) => {
  render(
    <RunHeader
      slug="s"
      job={j}
      reviewReady={false}
      fluencyReady={false}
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
  render(<RunHeader slug="s" job={finished} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
  const state = screen.getByText('Finished with errors')
  expect(state.querySelector('svg')).toBeInTheDocument()
  expect(state.querySelector('.rounded-full')).toBeNull()
  expect(state.closest('.rounded-full')).toHaveClass('bg-ochre-tint')
})

test('header word is "Running" whatever stage is current; the strip names the stage', () => {
  const reviewJob = job({
    status: 'running',
    stages: [
      { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
      { key: 'review', label: 'Review', state: 'current', done: 3, total: 10 },
    ],
  })
  render(
    <RunHeader slug="s" job={reviewJob} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />,
  )
  expect(screen.getByText('Running')).toBeInTheDocument()
  expect(screen.queryByText(/review stage/)).toBeNull()
})

test('Run pipeline opens the popup and starts nothing by itself', async () => {
  const onStart = vi.fn()
  render(<RunHeader slug="s" job={null} {...noop} onStart={onStart} />)
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(screen.getByRole('dialog', { name: 'Run pipeline' })).toBeInTheDocument()
  expect(onStart).not.toHaveBeenCalled()
  expect(screen.queryByText('Run started.')).toBeNull()
  expect(screen.queryByRole('button', { name: /^More/ })).toBeNull()
})

test('a refused start keeps the popup and its ticks', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'a run is already active' }))
  render(<RunHeader slug="s" job={null} {...noop} reviewReady onStart={onStart} />)
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  await userEvent.click(box('Review accepted lines'))
  await userEvent.click(await screen.findByRole('checkbox', { name: 'Aki' }))
  await userEvent.click(screen.getByRole('button', { name: 'Run whole game' }))
  expect(await screen.findByText('A run is already active.')).toBeInTheDocument()
  expect(box('Whole game')).toBeChecked()
  expect(box('Review accepted lines')).toBeChecked()
  await pressRunAgain()
  expect(onStart).toHaveBeenLastCalledWith({}, { review_accepted: true, fluency_accepted: false })
})

test('two presses on Run give one start, and a started run closes the popup', async () => {
  let answered = () => {}
  const onStart = vi.fn(() => new Promise<void>((resolve) => (answered = resolve)))
  render(<RunHeader slug="s" job={null} {...noop} onStart={onStart} />)
  await startWholeGame()
  await pressRunAgain()
  expect(onStart).toHaveBeenCalledTimes(1)
  expect(screen.getByRole('button', { name: 'Run whole game' })).toHaveAttribute('aria-busy', 'true')
  await act(async () => answered())
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('the popup starts fresh each time and reads the numbers again', async () => {
  render(<RunHeader slug="s" job={null} {...noop} reviewReady />)
  const open = () => userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  await open()
  await userEvent.click(box('Whole game'))
  await userEvent.click(box('Review accepted lines'))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  await open()
  expect(box('Whole game')).not.toBeChecked()
  expect(box('Review accepted lines')).not.toBeChecked()
  expect(api.getRunRoutes).toHaveBeenCalledTimes(2)
})

test('a run started elsewhere leaves the popup open with its ticks, and Run is refused', async () => {
  const onStart = vi.fn().mockRejectedValue(new ApiError(409, { detail: 'a run is already active' }))
  const { rerender } = render(<RunHeader slug="s" job={null} {...noop} onStart={onStart} />)
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  await userEvent.click(box('Whole game'))
  rerender(<RunHeader slug="s" job={job({ status: 'running' })} {...noop} onStart={onStart} />)
  expect(box('Whole game')).toBeChecked()
  await pressRunAgain()
  expect(await screen.findByText('A run is already active.')).toBeInTheDocument()
})

test('a 409 no review runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no review runner' }))
  render(
    <RunHeader
      slug="s"
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await startWholeGame()
  expect(
    await screen.findByText('Choose a review runner in Settings, or turn Review off.'),
  ).toBeInTheDocument()
})

test('a 409 no fluency runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no fluency runner' }))
  render(
    <RunHeader
      slug="s"
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await startWholeGame()
  expect(
    await screen.findByText('Choose a fluency runner in Settings, or turn Fluency off.'),
  ).toBeInTheDocument()
})

test('a 409 no escalate runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no escalate runner' }))
  render(
    <RunHeader
      slug="s"
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await startWholeGame()
  expect(
    await screen.findByText('Choose an escalate runner in Settings, or turn Escalate off.'),
  ).toBeInTheDocument()
})

test('a 409 no judge runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no judge runner' }))
  render(
    <RunHeader
      slug="s"
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await startWholeGame()
  expect(
    await screen.findByText('Choose a judge runner in Settings, or turn the Judge off.'),
  ).toBeInTheDocument()
})

test('a 409 no fallback runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no fallback runner' }))
  render(
    <RunHeader
      slug="s"
      job={null}
      reviewReady={false}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await startWholeGame()
  expect(
    await screen.findByText('Choose a fallback runner in Settings, or turn Fallback off.'),
  ).toBeInTheDocument()
})

const batchJob = (batch: unknown, over: Partial<JobOut> = {}) =>
  job({
    status: 'running',
    stages: [
      { key: 'draft', label: 'Draft', state: 'current', done: 0, total: 980 },
      { key: 'qc', label: 'QC', state: 'waiting', done: 0, total: null },
    ],
    summary: { stage: 'draft', batch },
    ...over,
  })
const row = (over: Record<string, unknown> = {}) => ({ id: 'b1', chunks: [0, 9], status: 'in_progress', done: 412, total: 980, ...over })

const noop = { reviewReady: false, fluencyReady: false, onStart: vi.fn(), onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() }

test('header shows a Waiting for batch pill beside the state word while a batch is out', () => {
  render(<RunHeader slug="s" job={batchJob([row()])} {...noop} />)
  expect(screen.getByText('Running')).toBeInTheDocument()
  expect(screen.getByText('Waiting for batch')).toBeInTheDocument()
})

test('header shows no batch pill for a missing or malformed batch summary, or a stopped run', () => {
  const { rerender } = render(<RunHeader slug="s" job={batchJob(undefined)} {...noop} />)
  expect(screen.queryByText('Waiting for batch')).toBeNull()
  rerender(<RunHeader slug="s" job={batchJob('junk')} {...noop} />)
  expect(screen.queryByText('Waiting for batch')).toBeNull()
  rerender(<RunHeader slug="s" job={batchJob([row()], { status: 'cancelled' })} {...noop} />)
  expect(screen.queryByText('Waiting for batch')).toBeNull()
})

const phoneNoop = { onStart: vi.fn(), onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() }

test('on a phone Pause and Stop share a full-width row of tall buttons', () => {
  render(<RunHeader slug="s" job={job({ status: 'running' })} reviewReady={false} fluencyReady={false} {...phoneNoop} />)
  const pause = screen.getByRole('button', { name: 'Pause' })
  const stop = screen.getByRole('button', { name: 'Stop' })
  for (const b of [pause, stop]) expect(b).toHaveClass('max-[720px]:h-10', 'max-[720px]:flex-1', 'justify-center')
  expect(pause.parentElement).toBe(stop.parentElement)
  expect(pause.parentElement).toHaveClass('max-[720px]:ml-0', 'max-[720px]:w-full')
})

test("on a phone a paused run's Resume and Stop share the row", () => {
  render(<RunHeader slug="s" job={job({ status: 'paused' })} reviewReady={false} fluencyReady={false} {...phoneNoop} />)
  const resume = screen.getByRole('button', { name: 'Resume' })
  const stop = screen.getByRole('button', { name: 'Stop' })
  for (const b of [resume, stop]) expect(b).toHaveClass('max-[720px]:h-10', 'max-[720px]:flex-1')
  expect(resume.parentElement).toBe(stop.parentElement)
})

test('on a phone Stopping fills the row like the button it replaces', () => {
  render(<RunHeader slug="s" job={job({ status: 'cancelled', finished_at: null })} reviewReady={false} fluencyReady={false} {...phoneNoop} />)
  expect(screen.getByRole('button', { name: 'Stopping' })).toHaveClass('max-[720px]:h-10', 'max-[720px]:flex-1')
})

test('a paused run whose last calls still run says Pausing, and only Stop works', async () => {
  const onStop = vi.fn()
  const props = { ...phoneNoop, reviewReady: false, fluencyReady: false, onStop }
  const { rerender } = render(<RunHeader slug="s" job={job({ status: 'paused', pausing: true })} {...props} />)
  expect(screen.getAllByText('Pausing')).toHaveLength(2) // the pill and the button
  expect(screen.queryByText('Paused')).toBeNull()
  const button = screen.getByRole('button', { name: 'Pausing' })
  expect(button).toBeDisabled()
  expect(button).toHaveAttribute('aria-busy', 'true')
  expect(screen.queryByRole('button', { name: 'Resume' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(onStop).toHaveBeenCalled()

  rerender(<RunHeader slug="s" job={job({ status: 'paused', pausing: false })} {...props} />)
  expect(screen.getByText('Paused')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Resume' })).toBeEnabled()
})

test('on a phone the elapsed time takes its own line', () => {
  render(
    <RunHeader
      slug="s"
      job={job({ status: 'done', started_at: '2026-10-22T00:00:00Z', finished_at: '2026-10-22T00:04:12Z' })}
      reviewReady={false}
      fluencyReady={false}
      {...phoneNoop}
    />,
  )
  expect(screen.getByText(/^4 min 12 s, started/)).toHaveClass('max-[720px]:basis-full')
})

beforeEach(mountToaster)

test.each(['cancelled', 'failed'] as const)('a %s run offers Resume beside Run pipeline', async (status) => {
  const onResume = vi.fn()
  render(
    <RunHeader slug="s" job={job({ status, finished_at: '2026-10-22T00:01:00Z' })} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={onResume} onStop={vi.fn()} />,
  )
  expect(screen.getByRole('button', { name: 'Run pipeline' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Resume' }))
  expect(onResume).toHaveBeenCalled()
})

test.each(['done', 'done_with_errors'] as const)('a %s run offers no Resume', (status) => {
  render(
    <RunHeader slug="s" job={job({ status, finished_at: '2026-10-22T00:01:00Z' })} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />,
  )
  expect(screen.queryByRole('button', { name: 'Resume' })).toBeNull()
})
