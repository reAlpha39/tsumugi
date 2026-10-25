import { act, renderHook, waitFor } from '@testing-library/react'
import * as api from '../../services/api'
import { deferred } from '../../test/deferred'
import { runItem } from '../../test/factories'
import { RUNS_PAGE, useRunList } from './useRunList'

afterEach(() => {
  vi.restoreAllMocks()
})

test('useRunList starts loading with [], then ready with the runs', async () => {
  const d = deferred<api.RunListPage>()
  vi.spyOn(api, 'listJobs').mockReturnValue(d.promise)

  const { result } = renderHook(() => useRunList('s'))
  expect(result.current.status).toBe('loading')
  expect(result.current.runs).toEqual([])

  const r1 = runItem({ id: 1 })
  d.resolve({ items: [r1], total: 1 })

  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.runs).toEqual([r1])
})

test('one page when total equals the items (listJobs called once with ("s", { limit: 500, offset: 0 }))', async () => {
  const r1 = runItem({ id: 1 })
  const r2 = runItem({ id: 2 })
  const spy = vi.spyOn(api, 'listJobs').mockResolvedValue({ items: [r1, r2], total: 2 })

  const { result } = renderHook(() => useRunList('s'))
  await waitFor(() => expect(result.current.status).toBe('ready'))

  expect(spy).toHaveBeenCalledTimes(1)
  expect(spy).toHaveBeenCalledWith('s', { limit: RUNS_PAGE, offset: 0 })
  expect(result.current.runs).toEqual([r1, r2])
})

test('with total: 3 and pages of 2 and 1 it calls again with offset: 2 and returns three runs', async () => {
  const r1 = runItem({ id: 1 })
  const r2 = runItem({ id: 2 })
  const r3 = runItem({ id: 3 })
  const spy = vi
    .spyOn(api, 'listJobs')
    .mockResolvedValueOnce({ items: [r1, r2], total: 3 })
    .mockResolvedValueOnce({ items: [r3], total: 3 })

  const { result } = renderHook(() => useRunList('s'))
  await waitFor(() => expect(result.current.status).toBe('ready'))

  expect(spy).toHaveBeenCalledTimes(2)
  expect(spy).toHaveBeenNthCalledWith(1, 's', { limit: 500, offset: 0 })
  expect(spy).toHaveBeenNthCalledWith(2, 's', { limit: 500, offset: 2 })
  expect(result.current.runs).toEqual([r1, r2, r3])
})

test('an empty second page with total: 5 stops (two calls, no loop)', async () => {
  const r1 = runItem({ id: 1 })
  const r2 = runItem({ id: 2 })
  const spy = vi
    .spyOn(api, 'listJobs')
    .mockResolvedValueOnce({ items: [r1, r2], total: 5 })
    .mockResolvedValueOnce({ items: [], total: 5 })

  const { result } = renderHook(() => useRunList('s'))
  await waitFor(() => expect(result.current.status).toBe('ready'))

  expect(spy).toHaveBeenCalledTimes(2)
  expect(spy).toHaveBeenNthCalledWith(1, 's', { limit: 500, offset: 0 })
  expect(spy).toHaveBeenNthCalledWith(2, 's', { limit: 500, offset: 2 })
  expect(result.current.runs).toEqual([r1, r2])
})

test('a rejection gives failed and []', async () => {
  vi.spyOn(api, 'listJobs').mockRejectedValue(new Error('network error'))

  const { result } = renderHook(() => useRunList('s'))
  await waitFor(() => expect(result.current.status).toBe('failed'))
  expect(result.current.runs).toEqual([])
})

test('reload() keeps the old runs and ready while the new read is pending, then shows the new runs', async () => {
  const r1 = runItem({ id: 1 })
  const r2 = runItem({ id: 2 })
  const d = deferred<api.RunListPage>()
  vi.spyOn(api, 'listJobs')
    .mockResolvedValueOnce({ items: [r1], total: 1 })
    .mockReturnValueOnce(d.promise)

  const { result } = renderHook(() => useRunList('s'))
  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.runs).toEqual([r1])

  act(() => {
    result.current.reload()
  })

  // while pending, runs and status stay as before
  expect(result.current.status).toBe('ready')
  expect(result.current.runs).toEqual([r1])

  d.resolve({ items: [r2, r1], total: 2 })
  await waitFor(() => expect(result.current.runs).toEqual([r2, r1]))
  expect(result.current.status).toBe('ready')
})

test('a failing reload keeps the old runs and sets failed', async () => {
  const r1 = runItem({ id: 1 })
  vi.spyOn(api, 'listJobs')
    .mockResolvedValueOnce({ items: [r1], total: 1 })
    .mockRejectedValueOnce(new Error('fetch failed'))

  const { result } = renderHook(() => useRunList('s'))
  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.runs).toEqual([r1])

  act(() => {
    result.current.reload()
  })

  await waitFor(() => expect(result.current.status).toBe('failed'))
  expect(result.current.runs).toEqual([r1])
})

test('two reloads whose replies arrive in reverse order show the second runs (Review Focus 1)', async () => {
  const r1 = runItem({ id: 1 })
  const r2 = runItem({ id: 2 })
  const r3 = runItem({ id: 3 })
  const d1 = deferred<api.RunListPage>()
  const d2 = deferred<api.RunListPage>()

  vi.spyOn(api, 'listJobs')
    .mockResolvedValueOnce({ items: [r1], total: 1 })
    .mockReturnValueOnce(d1.promise)
    .mockReturnValueOnce(d2.promise)

  const { result } = renderHook(() => useRunList('s'))
  await waitFor(() => expect(result.current.status).toBe('ready'))

  act(() => {
    result.current.reload()
  })
  act(() => {
    result.current.reload()
  })

  // Reply 2 arrives first
  d2.resolve({ items: [r3], total: 1 })
  await waitFor(() => expect(result.current.runs).toEqual([r3]))

  // Reply 1 arrives last
  d1.resolve({ items: [r2], total: 1 })

  // Verify second reload's result remains
  expect(result.current.runs).toEqual([r3])
})

test('a late reply of the previous slug after rerender with another slug is ignored and the new slugs runs show', async () => {
  const r1 = runItem({ id: 1 })
  const r2 = runItem({ id: 2 })
  const d1 = deferred<api.RunListPage>()
  const d2 = deferred<api.RunListPage>()

  vi.spyOn(api, 'listJobs').mockImplementation((slug) => {
    if (slug === 's1') return d1.promise
    return d2.promise
  })

  const { result, rerender } = renderHook(({ slug }) => useRunList(slug), {
    initialProps: { slug: 's1' },
  })

  expect(result.current.status).toBe('loading')
  expect(result.current.runs).toEqual([])

  rerender({ slug: 's2' })
  expect(result.current.status).toBe('loading')
  expect(result.current.runs).toEqual([])

  // Resolve s2 first
  d2.resolve({ items: [r2], total: 1 })
  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.runs).toEqual([r2])

  // Resolve s1 last
  d1.resolve({ items: [r1], total: 1 })

  // s2 runs must remain
  expect(result.current.runs).toEqual([r2])
})

test('the next successful read after failed gives ready', async () => {
  const r1 = runItem({ id: 1 })
  vi.spyOn(api, 'listJobs')
    .mockRejectedValueOnce(new Error('initial fail'))
    .mockResolvedValueOnce({ items: [r1], total: 1 })

  const { result } = renderHook(() => useRunList('s'))
  await waitFor(() => expect(result.current.status).toBe('failed'))
  expect(result.current.runs).toEqual([])

  act(() => {
    result.current.reload()
  })

  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.runs).toEqual([r1])
})
