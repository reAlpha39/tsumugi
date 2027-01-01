import { act, renderHook } from '@testing-library/react'
import { RUN_POLL_MS } from '../../context'
import * as api from '../../services/api'
import { deferred } from '../../test/deferred'
import { overview } from '../../test/factories'
import type { OverviewData, OverviewRun } from '../../types'
import { useOverview } from './useOverview'

const run = (status: OverviewRun['status']): OverviewRun => ({
  id: 1, status, pausing: false, created_at: '2026-10-31T00:00:00Z', started_at: null, finished_at: null, lines: 0, tokens_in: null, tokens_out: null,
})
const withRun = (status: OverviewRun['status']): OverviewData => overview({ last_run: run(status) })

beforeEach(() => {
  vi.useFakeTimers()
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

const tick = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

test('the hook loads on mount', async () => {
  const data = overview()
  const spy = vi.spyOn(api, 'getOverview').mockResolvedValue(data)
  const { result } = renderHook(() => useOverview('s'))
  expect(result.current).toEqual({ data: null, failed: false })
  await tick(0)
  expect(spy).toHaveBeenCalledWith('s')
  expect(result.current).toEqual({ data, failed: false })
})

test('the hook polls only while the latest run is live', async () => {
  for (const status of ['running', 'queued', 'paused'] as const) {
    const spy = vi.spyOn(api, 'getOverview').mockResolvedValue(withRun(status))
    const { unmount } = renderHook(() => useOverview('s'))
    await tick(0)
    expect(spy).toHaveBeenCalledTimes(1)
    await tick(RUN_POLL_MS)
    expect(spy).toHaveBeenCalledTimes(2)
    unmount()
    spy.mockRestore()
  }

  const done = vi.spyOn(api, 'getOverview').mockResolvedValue(withRun('done'))
  renderHook(() => useOverview('s'))
  await tick(0)
  await tick(RUN_POLL_MS * 3)
  expect(done).toHaveBeenCalledTimes(1)
})

test('the hook does not poll a project that has never run', async () => {
  const spy = vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  renderHook(() => useOverview('s'))
  await tick(0)
  await tick(RUN_POLL_MS * 3)
  expect(spy).toHaveBeenCalledTimes(1)
})

test('the hook stops polling once a live run finishes', async () => {
  const spy = vi.spyOn(api, 'getOverview').mockResolvedValueOnce(withRun('running')).mockResolvedValue(withRun('done'))
  const { result } = renderHook(() => useOverview('s'))
  await tick(0)
  await tick(RUN_POLL_MS)
  expect(spy).toHaveBeenCalledTimes(2)
  expect(result.current.data?.last_run?.status).toBe('done')
  await tick(RUN_POLL_MS * 3)
  expect(spy).toHaveBeenCalledTimes(2)
})

test('a run cancelled but not yet finished keeps polling until it has finished_at', async () => {
  const stopping = overview({ last_run: { ...run('cancelled'), finished_at: null } })
  const stopped = overview({ last_run: { ...run('cancelled'), finished_at: '2026-10-31T00:01:00Z' } })
  const spy = vi.spyOn(api, 'getOverview').mockResolvedValueOnce(stopping).mockResolvedValueOnce(stopping).mockResolvedValue(stopped)
  renderHook(() => useOverview('s'))
  await tick(0)
  await tick(RUN_POLL_MS)
  await tick(RUN_POLL_MS)
  expect(spy).toHaveBeenCalledTimes(3)
  await tick(RUN_POLL_MS * 3)
  expect(spy).toHaveBeenCalledTimes(3)
})

test('a read slower than the poll is not overtaken: one request is out, and its answer lands', async () => {
  const slow = deferred<OverviewData>()
  const spy = vi.spyOn(api, 'getOverview')
    .mockResolvedValueOnce(withRun('running'))
    .mockReturnValueOnce(slow.promise)
    .mockResolvedValue(withRun('running'))
  const { result } = renderHook(() => useOverview('s'))
  await tick(0)
  // one act each: ticks in one act are batched into a single render
  await tick(RUN_POLL_MS) // the poll is out
  await tick(RUN_POLL_MS)
  await tick(RUN_POLL_MS)
  expect(spy).toHaveBeenCalledTimes(2)
  const answer = withRun('paused')
  await act(async () => slow.resolve(answer))
  expect(result.current.data).toBe(answer)
  await tick(RUN_POLL_MS)
  expect(spy).toHaveBeenCalledTimes(3)
})

test('a poll that fails frees the way for the next tick and keeps the data on screen', async () => {
  const data = withRun('running')
  const spy = vi.spyOn(api, 'getOverview').mockResolvedValueOnce(data).mockRejectedValue(new Error('offline'))
  const { result } = renderHook(() => useOverview('s'))
  await tick(0)
  await tick(RUN_POLL_MS)
  await tick(RUN_POLL_MS)
  expect(spy).toHaveBeenCalledTimes(3)
  expect(result.current).toEqual({ data, failed: false })
})

test('a late answer for the project before changes nothing, and the new one is read at once', async () => {
  const old = deferred<OverviewData>()
  const spy = vi.spyOn(api, 'getOverview')
    .mockReturnValueOnce(old.promise)
    .mockResolvedValue(overview())
  const { result, rerender } = renderHook(({ slug }) => useOverview(slug), { initialProps: { slug: 'a' } })
  rerender({ slug: 'b' })
  expect(spy).toHaveBeenLastCalledWith('b')
  await tick(0)
  const mine = result.current.data
  await act(async () => old.resolve(withRun('running')))
  expect(result.current.data).toBe(mine)
  await tick(RUN_POLL_MS * 2) // the late answer's live run starts no polling
  expect(spy).toHaveBeenCalledTimes(2)
})

test('after unmount nothing is read or set any more', async () => {
  const late = deferred<OverviewData>()
  const spy = vi.spyOn(api, 'getOverview').mockResolvedValueOnce(withRun('running')).mockReturnValueOnce(late.promise)
  const { result, unmount } = renderHook(() => useOverview('s'))
  await tick(0)
  await tick(RUN_POLL_MS)
  const last = result.current
  unmount()
  await act(async () => late.resolve(withRun('running')))
  await tick(RUN_POLL_MS * 3)
  expect(result.current).toBe(last)
  expect(spy).toHaveBeenCalledTimes(2)
  expect(vi.getTimerCount()).toBe(0)
})

test('a slug change does not show the previous project', async () => {
  const data = overview()
  vi.spyOn(api, 'getOverview').mockResolvedValueOnce(data).mockReturnValue(new Promise(() => {}))
  const { result, rerender } = renderHook(({ slug }) => useOverview(slug), { initialProps: { slug: 'a' } })
  await tick(0)
  expect(result.current.data).toBe(data)
  rerender({ slug: 'b' })
  expect(result.current).toEqual({ data: null, failed: false })
})

test('a failed first load reports failed with no data', async () => {
  vi.spyOn(api, 'getOverview').mockRejectedValue(new Error('offline'))
  const { result } = renderHook(() => useOverview('s'))
  await tick(0)
  expect(result.current).toEqual({ data: null, failed: true })
})
