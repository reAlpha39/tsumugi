import { beforeEach } from 'vitest'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ApiError } from '../../services/api'
import { job } from '../../test/factories'
import type { JobOut } from '../../types'
import { RunHeader } from './RunHeader'
import { findToast, mountToaster, toastTone } from '../../test/toast'

/** An accepted-lines option in the ⋯ menu, opened if needed; null when the menu or the option is not there. */
function option(name: string): HTMLElement | null {
  const more = screen.queryByRole('button', { name: /^More/ })
  if (more && !screen.queryByRole('menu')) fireEvent.click(more)
  return screen.queryByRole('menuitemcheckbox', { name })
}

test('header buttons follow job state', async () => {
  const handlers = { reviewReady: false, fluencyReady: false, onStart: vi.fn(), onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() }
  const { rerender, container } = render(<RunHeader job={null} {...handlers} />)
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
  expect(within(container).getAllByRole('button').map((b) => b.textContent)).toEqual(['Stopping'])
  expect(screen.getByRole('button', { name: 'Stopping' })).toBeDisabled()
  rerender(<RunHeader job={job({ status: 'cancelled', finished_at: '2026-10-22T00:01:00Z' })} {...handlers} />)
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
  render(<RunHeader job={shown} reviewReady={false} fluencyReady={false} onStart={handler} onPause={handler} onResume={handler} onStop={handler} />)
  await userEvent.click(screen.getByRole('button', { name }))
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
  render(<RunHeader job={null} reviewReady={false} fluencyReady={false} onStart={onStart} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(await screen.findByText('Choose a draft runner in Settings first.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(await screen.findByText('A run is already active.')).toBeInTheDocument()
})

test('a refused pause shows the backend detail', async () => {
  const onPause = vi.fn().mockRejectedValue(new ApiError(409, { detail: 'cannot pause a job that is done' }))
  render(
    <RunHeader job={job({ status: 'running' })} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={onPause} onResume={vi.fn()} onStop={vi.fn()} />,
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
  render(<RunHeader job={finished} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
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
  render(<RunHeader job={finished} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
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
    <RunHeader job={reviewJob} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />,
  )
  expect(screen.getByText('Running')).toBeInTheDocument()
  expect(screen.queryByText(/review stage/)).toBeNull()
})

test('the accepted-lines options are hidden without a review runner and while a run is live', () => {
  const { rerender } = render(
    <RunHeader
      job={null}
      reviewReady={false}
      fluencyReady={false}
      onStart={vi.fn()}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  expect(option('Review accepted lines')).toBeNull()

  rerender(
    <RunHeader
      job={job({ status: 'running' })}
      reviewReady={true}
      fluencyReady={false}
      onStart={vi.fn()}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  expect(option('Review accepted lines')).toBeNull()

  rerender(
    <RunHeader
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={vi.fn()}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  expect(option('Review accepted lines')!).toBeInTheDocument()
  expect(option('Review accepted lines')!).not.toBeChecked()
})

test('Run pipeline passes review_accepted from the menu option', async () => {
  const onStart = vi.fn()
  const { rerender } = render(
    <RunHeader
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )

  expect(option('Review accepted lines')).not.toBeChecked()

  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(onStart).toHaveBeenCalledWith({ review_accepted: false, fluency_accepted: false })

  onStart.mockClear()
  await userEvent.click(option('Review accepted lines')!)
  expect(option('Review accepted lines')).toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(onStart).toHaveBeenCalledWith({ review_accepted: true, fluency_accepted: false })

  onStart.mockClear()
  rerender(
    <RunHeader
      job={null}
      reviewReady={false}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(onStart).toHaveBeenCalledWith({ review_accepted: false, fluency_accepted: false })
})

test('a 409 no review runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no review runner' }))
  render(
    <RunHeader
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(
    await screen.findByText('Choose a review runner in Settings, or turn Review off.'),
  ).toBeInTheDocument()
})

test('a 409 no fluency runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no fluency runner' }))
  render(
    <RunHeader
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(
    await screen.findByText('Choose a fluency runner in Settings, or turn Fluency off.'),
  ).toBeInTheDocument()
})

test('a 409 no escalate runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no escalate runner' }))
  render(
    <RunHeader
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(
    await screen.findByText('Choose an escalate runner in Settings, or turn Escalate off.'),
  ).toBeInTheDocument()
})

test('a 409 no judge runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no judge runner' }))
  render(
    <RunHeader
      job={null}
      reviewReady={true}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(
    await screen.findByText('Choose a judge runner in Settings, or turn the Judge off.'),
  ).toBeInTheDocument()
})

test('a 409 no fallback runner explains what to do', async () => {
  const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'no fallback runner' }))
  render(
    <RunHeader
      job={null}
      reviewReady={false}
      fluencyReady={false}
      onStart={onStart}
      onPause={vi.fn()}
      onResume={vi.fn()}
      onStop={vi.fn()}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
  expect(
    await screen.findByText('Choose a fallback runner in Settings, or turn Fallback off.'),
  ).toBeInTheDocument()
})

describe('the review-accepted option does not carry over', () => {
  const LABEL = 'Review accepted lines'
  const handlers = { onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() }

  test('after a run that started with it ticked, the next start sends false', async () => {
    const onStart = vi.fn()
    const { rerender } = render(<RunHeader job={null} reviewReady={true} fluencyReady={false} onStart={onStart} {...handlers} />)
    await userEvent.click(option(LABEL)!)
    await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: true, fluency_accepted: false })

    rerender(<RunHeader job={job({ status: 'running' })} reviewReady={true} fluencyReady={false} onStart={onStart} {...handlers} />)
    rerender(
      <RunHeader
        job={job({ status: 'done', finished_at: '2026-10-22T00:05:00Z' })}
        reviewReady={true}
        fluencyReady={false}
        onStart={onStart}
        {...handlers}
      />,
    )
    expect(option(LABEL)!).not.toBeChecked()
    await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: false, fluency_accepted: false })
  })

  test('a start that fails keeps the box ticked for the retry', async () => {
    const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'a run is already active' }))
    render(<RunHeader job={null} reviewReady={true} fluencyReady={false} onStart={onStart} {...handlers} />)
    await userEvent.click(option(LABEL)!)
    await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
    await screen.findByText('A run is already active.')
    expect(option(LABEL)!).toBeChecked()
  })

  test('when the review runner goes away and comes back the box is unchecked', () => {
    const { rerender } = render(<RunHeader job={null} reviewReady={true} fluencyReady={false} onStart={vi.fn()} {...handlers} />)
    fireEvent.click(option(LABEL)!)
    expect(option(LABEL)!).toBeChecked()

    rerender(<RunHeader job={null} reviewReady={false} fluencyReady={false} onStart={vi.fn()} {...handlers} />)
    expect(option(LABEL)).toBeNull()
    rerender(<RunHeader job={null} reviewReady={true} fluencyReady={false} onStart={vi.fn()} {...handlers} />)
    expect(option(LABEL)!).not.toBeChecked()
  })
})

describe('the polish-accepted option', () => {
  const REVIEW = 'Review accepted lines'
  const POLISH = 'Polish accepted lines'
  const handlers = { onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() }
  const header = (
    props: { job?: ReturnType<typeof job> | null; reviewReady?: boolean; fluencyReady?: boolean },
    onStart = vi.fn(),
  ) => (
    <RunHeader
      job={props.job ?? null}
      reviewReady={props.reviewReady ?? false}
      fluencyReady={props.fluencyReady ?? false}
      onStart={onStart}
      {...handlers}
    />
  )

  test('it shows only with a fluency runner, not while a run is live, and starts unticked', () => {
    const { rerender } = render(header({ fluencyReady: false }))
    expect(option(POLISH)).toBeNull()

    rerender(header({ fluencyReady: true, job: job({ status: 'running' }) }))
    expect(option(POLISH)).toBeNull()

    rerender(header({ fluencyReady: true }))
    expect(option(POLISH)!).toBeInTheDocument()
    expect(option(POLISH)!).not.toBeChecked()
  })

  test('each box is independent of the other runner', () => {
    const { rerender } = render(header({ reviewReady: true, fluencyReady: false }))
    expect(option(REVIEW)!).toBeInTheDocument()
    expect(option(POLISH)).toBeNull()

    rerender(header({ reviewReady: false, fluencyReady: true }))
    expect(option(REVIEW)).toBeNull()
    expect(option(POLISH)!).toBeInTheDocument()
  })

  test('Run pipeline sends each option true only when its runner is ready and its box is ticked', async () => {
    const onStart = vi.fn()
    const { rerender } = render(header({ reviewReady: true, fluencyReady: true }, onStart))
    const run = () => userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))

    await run()
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: false, fluency_accepted: false })

    await userEvent.click(option(POLISH)!)
    await run()
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: false, fluency_accepted: true })

    await userEvent.click(option(REVIEW)!)
    await run()
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: true, fluency_accepted: true })

    await userEvent.click(option(POLISH)!)
    await run()
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: true, fluency_accepted: false })

    // Both ticked, then the fluency runner goes away: only the review option is still sent.
    await userEvent.click(option(POLISH)!)
    rerender(header({ reviewReady: true, fluencyReady: false }, onStart))
    await run()
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: true, fluency_accepted: false })
  })

  test('after a run that started with it ticked, the next start sends false', async () => {
    const onStart = vi.fn()
    const { rerender } = render(header({ reviewReady: true, fluencyReady: true }, onStart))
    await userEvent.click(option(POLISH)!)
    await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: false, fluency_accepted: true })

    rerender(header({ reviewReady: true, fluencyReady: true, job: job({ status: 'running' }) }, onStart))
    rerender(
      header(
        {
          reviewReady: true,
          fluencyReady: true,
          job: job({ status: 'done', finished_at: '2026-10-22T00:05:00Z' }),
        },
        onStart,
      ),
    )
    expect(option(POLISH)!).not.toBeChecked()
    await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
    expect(onStart).toHaveBeenLastCalledWith({ review_accepted: false, fluency_accepted: false })
  })

  test('a start that fails keeps the box ticked for the retry', async () => {
    const onStart = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'a run is already active' }))
    render(header({ fluencyReady: true }, onStart))
    await userEvent.click(option(POLISH)!)
    await userEvent.click(screen.getByRole('button', { name: 'Run pipeline' }))
    await screen.findByText('A run is already active.')
    expect(option(POLISH)!).toBeChecked()
  })

  test('when the fluency runner goes away and comes back the box is unchecked', () => {
    const { rerender } = render(header({ fluencyReady: true }))
    fireEvent.click(option(POLISH)!)
    expect(option(POLISH)!).toBeChecked()

    rerender(header({ fluencyReady: false }))
    expect(option(POLISH)).toBeNull()
    rerender(header({ fluencyReady: true }))
    expect(option(POLISH)!).not.toBeChecked()
  })

  test('removing one runner clears only its own box', () => {
    const { rerender } = render(header({ reviewReady: true, fluencyReady: true }))
    fireEvent.click(option(REVIEW)!)
    fireEvent.click(option(POLISH)!)

    rerender(header({ reviewReady: true, fluencyReady: false }))
    expect(option(REVIEW)!).toBeChecked()
    rerender(header({ reviewReady: true, fluencyReady: true }))
    expect(option(POLISH)!).not.toBeChecked()

    fireEvent.click(option(POLISH)!)
    rerender(header({ reviewReady: false, fluencyReady: true }))
    expect(option(POLISH)!).toBeChecked()
    rerender(header({ reviewReady: true, fluencyReady: true }))
    expect(option(REVIEW)!).not.toBeChecked()
  })

  test('a live run clears a ticked box even when the run was started elsewhere', () => {
    const { rerender } = render(header({ reviewReady: true, fluencyReady: true }))
    fireEvent.click(option(POLISH)!)
    rerender(header({ reviewReady: true, fluencyReady: true, job: job({ status: 'paused' }) }))
    rerender(header({ reviewReady: true, fluencyReady: true }))
    expect(option(POLISH)!).not.toBeChecked()
  })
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
  render(<RunHeader job={batchJob([row()])} {...noop} />)
  expect(screen.getByText('Running')).toBeInTheDocument()
  expect(screen.getByText('Waiting for batch')).toBeInTheDocument()
})

test('header shows no batch pill for a missing or malformed batch summary, or a stopped run', () => {
  const { rerender } = render(<RunHeader job={batchJob(undefined)} {...noop} />)
  expect(screen.queryByText('Waiting for batch')).toBeNull()
  rerender(<RunHeader job={batchJob('junk')} {...noop} />)
  expect(screen.queryByText('Waiting for batch')).toBeNull()
  rerender(<RunHeader job={batchJob([row()], { status: 'cancelled' })} {...noop} />)
  expect(screen.queryByText('Waiting for batch')).toBeNull()
})

test('the accepted-lines options sit in the menu after Run pipeline, which stays open and marks its button while one is on', async () => {
  render(<RunHeader job={null} reviewReady fluencyReady onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />)
  const more = screen.getByRole('button', { name: 'More' })
  expect(screen.getByRole('button', { name: 'Run pipeline' }).nextElementSibling).toContainElement(more)
  await userEvent.click(more)
  expect(option('Review accepted lines')).toHaveFocus()
  await userEvent.keyboard('{ArrowDown}')
  expect(option('Polish accepted lines')).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(screen.getByRole('menu')).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('menu')).toBeNull()
  expect(more).toHaveFocus()
  expect(more).toHaveAccessibleName('More, options on')
})

test('with neither a review nor a fluency runner there is no menu', () => {
  render(<RunHeader job={null} {...noop} />)
  expect(screen.queryByRole('button', { name: /^More/ })).toBeNull()
})

const phoneNoop = { onStart: vi.fn(), onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() }

test('on a phone Pause and Stop share a full-width row of tall buttons', () => {
  render(<RunHeader job={job({ status: 'running' })} reviewReady={false} fluencyReady={false} {...phoneNoop} />)
  const pause = screen.getByRole('button', { name: 'Pause' })
  const stop = screen.getByRole('button', { name: 'Stop' })
  for (const b of [pause, stop]) expect(b).toHaveClass('max-[720px]:h-10', 'max-[720px]:flex-1', 'justify-center')
  expect(pause.parentElement).toBe(stop.parentElement)
  expect(pause.parentElement).toHaveClass('max-[720px]:ml-0', 'max-[720px]:w-full')
})

test("on a phone a paused run's Resume and Stop share the row", () => {
  render(<RunHeader job={job({ status: 'paused' })} reviewReady={false} fluencyReady={false} {...phoneNoop} />)
  const resume = screen.getByRole('button', { name: 'Resume' })
  const stop = screen.getByRole('button', { name: 'Stop' })
  for (const b of [resume, stop]) expect(b).toHaveClass('max-[720px]:h-10', 'max-[720px]:flex-1')
  expect(resume.parentElement).toBe(stop.parentElement)
})

test('on a phone Stopping fills the row like the button it replaces', () => {
  render(<RunHeader job={job({ status: 'cancelled', finished_at: null })} reviewReady={false} fluencyReady={false} {...phoneNoop} />)
  expect(screen.getByRole('button', { name: 'Stopping' })).toHaveClass('max-[720px]:h-10', 'max-[720px]:flex-1')
})

test('a paused run whose last calls still run says Pausing, and only Stop works', async () => {
  const onStop = vi.fn()
  const props = { ...phoneNoop, reviewReady: false, fluencyReady: false, onStop }
  const { rerender } = render(<RunHeader job={job({ status: 'paused', pausing: true })} {...props} />)
  expect(screen.getAllByText('Pausing')).toHaveLength(2) // the pill and the button
  expect(screen.queryByText('Paused')).toBeNull()
  const button = screen.getByRole('button', { name: 'Pausing' })
  expect(button).toBeDisabled()
  expect(button).toHaveAttribute('aria-busy', 'true')
  expect(screen.queryByRole('button', { name: 'Resume' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(onStop).toHaveBeenCalled()

  rerender(<RunHeader job={job({ status: 'paused', pausing: false })} {...props} />)
  expect(screen.getByText('Paused')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Resume' })).toBeEnabled()
})

test('on a phone the elapsed time takes its own line', () => {
  render(
    <RunHeader
      job={job({ status: 'done', started_at: '2026-10-22T00:00:00Z', finished_at: '2026-10-22T00:04:12Z' })}
      reviewReady={false}
      fluencyReady={false}
      {...phoneNoop}
    />,
  )
  expect(screen.getByText(/^4 min 12 s, started/)).toHaveClass('max-[720px]:basis-full')
})

test('on a phone the menu button is as tall as the buttons beside it', () => {
  render(<RunHeader job={null} reviewReady fluencyReady {...phoneNoop} />)
  expect(screen.getByRole('button', { name: 'More' })).toHaveClass('max-[720px]:h-10')
})

beforeEach(mountToaster)

test.each(['cancelled', 'failed'] as const)('a %s run offers Resume beside Run pipeline', async (status) => {
  const onResume = vi.fn()
  render(
    <RunHeader job={job({ status, finished_at: '2026-10-22T00:01:00Z' })} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={onResume} onStop={vi.fn()} />,
  )
  expect(screen.getByRole('button', { name: 'Run pipeline' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Resume' }))
  expect(onResume).toHaveBeenCalled()
})

test.each(['done', 'done_with_errors'] as const)('a %s run offers no Resume', (status) => {
  render(
    <RunHeader job={job({ status, finished_at: '2026-10-22T00:01:00Z' })} reviewReady={false} fluencyReady={false} onStart={vi.fn()} onPause={vi.fn()} onResume={vi.fn()} onStop={vi.fn()} />,
  )
  expect(screen.queryByRole('button', { name: 'Resume' })).toBeNull()
})
