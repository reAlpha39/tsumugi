import { act, renderHook } from '@testing-library/react'
import { RUN_POLL_MS } from '../../context'
import * as api from '../../services/api'
import { deferred } from '../../test/deferred'
import { overview } from '../../test/factories'
import type { OverviewData, OverviewRun } from '../../types'
import { useOverview } from './useOverview'

const run = (status: OverviewRun['status']): OverviewRun => ({
  id: 1, status, created_at: '2026-10-31T00:00:00Z', started_at: null, finished_at: null, lines: 0, tokens_in: null, tokens_out: null,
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

test('the hook ignores a response after the slug changed or the page unmounted', async () => {
  const first = deferred<OverviewData>()
  const second = deferred<OverviewData>()
  vi.spyOn(api, 'getOverview').mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
  const { result, rerender, unmount } = renderHook(({ slug }) => useOverview(slug), { initialProps: { slug: 'a' } })
  rerender({ slug: 'b' })
  const late = overview({ progress: { ...overview().progress, total: 111 } })
  const current = overview({ progress: { ...overview().progress, total: 222 } })
  await act(async () => first.resolve(late))
  expect(result.current.data).toBeNull()
  await act(async () => second.resolve(current))
  expect(result.current.data).toBe(current)

  const third = deferred<OverviewData>()
  vi.spyOn(api, 'getOverview').mockReturnValueOnce(third.promise)
  const again = renderHook(() => useOverview('c'))
  again.unmount()
  unmount()
  await act(async () => third.resolve(overview()))
  expect(again.result.current.data).toBeNull()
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

test('a poll error keeps the data on screen', async () => {
  const data = withRun('running')
  vi.spyOn(api, 'getOverview').mockResolvedValueOnce(data).mockRejectedValue(new Error('offline'))
  const { result } = renderHook(() => useOverview('s'))
  await tick(0)
  await tick(RUN_POLL_MS)
  expect(result.current).toEqual({ data, failed: false })
})

test('a failed first load reports failed with no data', async () => {
  vi.spyOn(api, 'getOverview').mockRejectedValue(new Error('offline'))
  const { result } = renderHook(() => useOverview('s'))
  await tick(0)
  expect(result.current).toEqual({ data: null, failed: true })
})
