import { act, renderHook, waitFor } from '@testing-library/react'
import { createElement, type ReactNode } from 'react'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { ev, job } from '../../test/factories'
import type { EventOut, JobOut } from '../../types'
import { useRunStream } from './useRunStream'

interface Handlers {
  after: number
  onLog: (event: EventOut) => void
  onJob: (job: JobOut) => void
  onError: (err: unknown) => void
}

/** A running job whose stream the test drives; `refresh` is the project shell's. */
async function following(refresh: () => void) {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
  vi.spyOn(api, 'getJobLog').mockResolvedValue([])
  let handlers: Handlers | undefined
  vi.spyOn(api, 'openJobStream').mockImplementation((_s, _id, after, h) => {
    handlers = { after, ...h }
    return () => {}
  })
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(
      MemoryRouter,
      null,
      createElement(
        Routes,
        null,
        createElement(Route, { element: createElement(Outlet, { context: { refresh } }) }, createElement(Route, { index: true, element: children })),
      ),
    )
  const hook = renderHook(() => useRunStream('s'), { wrapper })
  await waitFor(() => expect(handlers).toBeDefined())
  return { ...hook, handlers: handlers! }
}

const NONE = { review_accepted: false, fluency_accepted: false }

test('useRunStream: a stream refused with 401 lets the shell show the start.bat link', async () => {
  const refresh = vi.fn()
  const { result, handlers } = await following(refresh)
  act(() => handlers.onError(new ApiError(401, { detail: 'login required' })))
  expect(refresh).toHaveBeenCalled()
  expect(result.current.failed).toBe(false)
})

test('useRunStream: a stream that ends with the job unreadable says so', async () => {
  const refresh = vi.fn()
  const { result, handlers } = await following(refresh)
  act(() => handlers.onError(new ApiError(500, null)))
  expect(result.current.failed).toBe(true)
  expect(refresh).not.toHaveBeenCalled()
})

test('useRunStream loads history then streams new events', async () => {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
  vi.spyOn(api, 'getJobLog').mockResolvedValue([ev({ id: 1 }), ev({ id: 2 })])
  let handlers: Handlers | undefined
  vi.spyOn(api, 'openJobStream').mockImplementation((_s, _id, after, h) => {
    handlers = { after, ...h }
    return () => {}
  })
  const { result } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(handlers?.after).toBe(2))
  act(() => handlers!.onLog(ev({ id: 3 })))
  act(() => handlers!.onJob(job({ id: 9, status: 'done' })))
  expect(result.current.events.map((e) => e.id)).toEqual([1, 2, 3])
  expect(result.current.job?.status).toBe('done')
})

test('useRunStream opens no stream for a finished job', async () => {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(
    job({ id: 9, status: 'done', finished_at: '2026-10-22T00:01:00Z' }),
  )
  vi.spyOn(api, 'getJobLog').mockResolvedValue([ev({ id: 1 })])
  const open = vi.spyOn(api, 'openJobStream')
  const { result } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(result.current.events).toHaveLength(1))
  expect(open).not.toHaveBeenCalled()
})

test('useRunStream: no run yet, then start opens the new run and closes on unmount', async () => {
  vi.spyOn(api, 'getLatestJob')
    .mockRejectedValueOnce(new ApiError(404, { detail: 'no run yet' }))
    .mockResolvedValueOnce(job({ id: 4, status: 'queued' }))
  const log = vi.spyOn(api, 'getJobLog')
  const run = vi.spyOn(api, 'runPipeline').mockResolvedValue({ id: 4 })
  const close = vi.fn()
  const open = vi.spyOn(api, 'openJobStream').mockReturnValue(close)
  const { result, unmount } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(result.current.loaded).toBe(true))
  expect(result.current.job).toBeNull()
  expect(log).not.toHaveBeenCalled()
  await act(() => result.current.start({}, NONE))
  expect(run).toHaveBeenCalledWith('s', {}, NONE)
  expect(result.current.job?.id).toBe(4)
  expect(open).toHaveBeenCalledWith('s', 4, 0, expect.anything())
  unmount()
  expect(close).toHaveBeenCalled()
})

test('useRunStream: start forwards the scope and both accepted-line options to runPipeline', async () => {
  vi.spyOn(api, 'getLatestJob')
    .mockRejectedValueOnce(new ApiError(404, { detail: 'no run yet' }))
    .mockResolvedValueOnce(job({ id: 4, status: 'queued' }))
  const run = vi.spyOn(api, 'runPipeline').mockResolvedValue({ id: 4 })
  vi.spyOn(api, 'openJobStream').mockReturnValue(vi.fn())
  const { result } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(result.current.loaded).toBe(true))
  await act(() => result.current.start({ file_ids: [2] }, { review_accepted: false, fluency_accepted: true }))
  expect(run).toHaveBeenCalledWith('s', { file_ids: [2] }, { review_accepted: false, fluency_accepted: true })
})

test('useRunStream: a pause reply never undoes a finished job from the stream', async () => {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
  vi.spyOn(api, 'getJobLog').mockResolvedValue([])
  let handlers: Handlers | undefined
  vi.spyOn(api, 'openJobStream').mockImplementation((_s, _id, after, h) => {
    handlers = { after, ...h }
    return () => {}
  })
  let reply: (job: JobOut) => void = () => {}
  vi.spyOn(api, 'stopJob').mockReturnValue(new Promise((resolve) => (reply = resolve)))
  const { result } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(handlers).toBeDefined())
  let stopped: Promise<void> = Promise.resolve()
  act(() => {
    stopped = result.current.stop()
  })
  act(() => handlers!.onJob(job({ id: 9, status: 'cancelled', finished_at: '2026-10-22T00:01:00Z' })))
  await act(async () => {
    reply(job({ id: 9, status: 'cancelled', finished_at: null }))
    await stopped
  })
  expect(result.current.job?.finished_at).toBe('2026-10-22T00:01:00Z')
})

test('useRunStream: a late pause reply does not bring Pausing back', async () => {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
  vi.spyOn(api, 'getJobLog').mockResolvedValue([])
  let handlers: Handlers | undefined
  vi.spyOn(api, 'openJobStream').mockImplementation((_s, _id, after, h) => {
    handlers = { after, ...h }
    return () => {}
  })
  let reply: (job: JobOut) => void = () => {}
  vi.spyOn(api, 'pauseJob').mockReturnValue(new Promise((resolve) => (reply = resolve)))
  const { result } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(handlers).toBeDefined())
  let paused: Promise<void> = Promise.resolve()
  act(() => {
    paused = result.current.pause()
  })
  act(() => handlers!.onJob(job({ id: 9, status: 'paused', pausing: false }))) // the stream sends it once
  await act(async () => {
    reply(job({ id: 9, status: 'paused', pausing: true }))
    await paused
  })
  expect(result.current.job).toMatchObject({ status: 'paused', pausing: false })
})

test('useRunStream: the run is known before its history downloads, and the stream opens after it from its last id', async () => {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'running' }))
  let release: (events: EventOut[]) => void = () => {}
  vi.spyOn(api, 'getJobLog').mockReturnValue(new Promise((resolve) => (release = resolve)))
  const open = vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const { result } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(result.current.loaded).toBe(true))
  expect(result.current.job?.id).toBe(9)
  expect(result.current.historyLoaded).toBe(false)
  expect(open).not.toHaveBeenCalled() // events sent meanwhile are read from the stream once, after the history
  await act(async () => release([ev({ id: 1 }), ev({ id: 2 })]))
  expect(result.current.historyLoaded).toBe(true)
  expect(result.current.events.map((e) => e.id)).toEqual([1, 2])
  expect(open).toHaveBeenCalledWith('s', 9, 2, expect.anything())
})

test('useRunStream: a start while the history downloads is not overwritten by that history', async () => {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'done', finished_at: '2026-10-22T00:01:00Z' }))
  let release: (events: EventOut[]) => void = () => {}
  vi.spyOn(api, 'getJobLog').mockReturnValue(new Promise((resolve) => (release = resolve)))
  vi.spyOn(api, 'runPipeline').mockResolvedValue({ id: 10 })
  const open = vi.spyOn(api, 'openJobStream').mockReturnValue(() => {})
  const { result } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(result.current.loaded).toBe(true))
  await act(() => result.current.start({}, NONE))
  await act(async () => release([ev({ id: 1 })]))
  expect(result.current.events).toEqual([])
  expect(open).toHaveBeenCalledTimes(1)
  expect(open).toHaveBeenCalledWith('s', 10, 0, expect.anything())
})

test('useRunStream: resume reopens a stopped run and follows it after its history', async () => {
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ id: 9, status: 'cancelled', finished_at: '2026-10-22T00:01:00Z' }))
  vi.spyOn(api, 'getJobLog').mockResolvedValue([ev({ id: 1 }), ev({ id: 2 })])
  const open = vi.spyOn(api, 'openJobStream').mockReturnValue(vi.fn())
  const reopen = vi.spyOn(api, 'continueJob').mockResolvedValue(job({ id: 9, status: 'queued', finished_at: null }))
  const { result } = renderHook(() => useRunStream('s'))
  await waitFor(() => expect(result.current.historyLoaded).toBe(true))
  expect(open).not.toHaveBeenCalled()
  await act(() => result.current.resume())
  expect(reopen).toHaveBeenCalledWith('s', 9)
  expect(result.current.job?.status).toBe('queued')
  expect(result.current.events.map((e) => e.id)).toEqual([1, 2])
  expect(open).toHaveBeenCalledWith('s', 9, 2, expect.anything())
})
