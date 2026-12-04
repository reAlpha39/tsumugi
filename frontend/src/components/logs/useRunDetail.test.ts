import { act, renderHook, waitFor } from '@testing-library/react'
import * as api from '../../services/api'
import { deferred } from '../../test/deferred'
import { ev, job } from '../../test/factories'
import type { EventOut, JobOut } from '../../types'
import { useRunDetail } from './useRunDetail'

afterEach(() => {
  vi.restoreAllMocks()
})

test('useRunDetail starts loading with job: null, after read ready with job and events', async () => {
  const j1 = job({ id: 9 })
  const e1 = ev({ id: 1 })
  const jd = deferred<JobOut>()
  const ld = deferred<EventOut[]>()

  vi.spyOn(api, 'getJob').mockReturnValue(jd.promise)
  vi.spyOn(api, 'getJobLog').mockReturnValue(ld.promise)

  const { result } = renderHook(() => useRunDetail('s', 9))
  expect(result.current.status).toBe('loading')
  expect(result.current.job).toBeNull()
  expect(result.current.events).toEqual([])
  expect(result.current.refreshing).toBe(false)

  jd.resolve(j1)
  ld.resolve([e1])

  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.job).toEqual(j1)
  expect(result.current.events).toEqual([e1])
  expect(result.current.refreshing).toBe(false)
})

test('a log of 500 events (ids 1 to 500) followed by 5 more calls getJobLog("s", 9, { after: 0 }) then { after: 500 } and returns 505 events', async () => {
  const j1 = job({ id: 9 })
  const page1 = Array.from({ length: 500 }, (_, i) => ev({ id: i + 1 }))
  const page2 = Array.from({ length: 5 }, (_, i) => ev({ id: 501 + i }))

  vi.spyOn(api, 'getJob').mockResolvedValue(j1)
  const logSpy = vi
    .spyOn(api, 'getJobLog')
    .mockResolvedValueOnce(page1)
    .mockResolvedValueOnce(page2)

  const { result } = renderHook(() => useRunDetail('s', 9))
  await waitFor(() => expect(result.current.status).toBe('ready'))

  expect(logSpy).toHaveBeenCalledTimes(2)
  expect(logSpy).toHaveBeenNthCalledWith(1, 's', 9, { after: 0, limit: 500 })
  expect(logSpy).toHaveBeenNthCalledWith(2, 's', 9, { after: 500, limit: 500 })
  expect(result.current.events).toHaveLength(505)
})

test('getJob rejecting gives failed with job: null', async () => {
  vi.spyOn(api, 'getJob').mockRejectedValue(new Error('job not found'))
  vi.spyOn(api, 'getJobLog').mockResolvedValue([])

  const { result } = renderHook(() => useRunDetail('s', 9))
  await waitFor(() => expect(result.current.status).toBe('failed'))
  expect(result.current.job).toBeNull()
  expect(result.current.events).toEqual([])
})

test('getJobLog rejecting gives failed with job: null', async () => {
  vi.spyOn(api, 'getJob').mockResolvedValue(job({ id: 9 }))
  vi.spyOn(api, 'getJobLog').mockRejectedValue(new Error('log failed'))

  const { result } = renderHook(() => useRunDetail('s', 9))
  await waitFor(() => expect(result.current.status).toBe('failed'))
  expect(result.current.job).toBeNull()
  expect(result.current.events).toEqual([])
})

test('refresh() sets refreshing true with old job and events still returned, then new ones with refreshing false', async () => {
  const j1 = job({ id: 9, status: 'running' })
  const j2 = job({ id: 9, status: 'done' })
  const e1 = ev({ id: 1 })
  const e2 = ev({ id: 2 })

  const jd = deferred<JobOut>()
  const ld = deferred<EventOut[]>()

  vi.spyOn(api, 'getJob')
    .mockResolvedValueOnce(j1)
    .mockReturnValueOnce(jd.promise)
  vi.spyOn(api, 'getJobLog')
    .mockResolvedValueOnce([e1])
    .mockReturnValueOnce(ld.promise)

  const { result } = renderHook(() => useRunDetail('s', 9))
  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.job).toEqual(j1)
  expect(result.current.events).toEqual([e1])

  act(() => {
    result.current.refresh()
  })

  // while refreshing, keeps old snapshot and refreshing is true
  expect(result.current.refreshing).toBe(true)
  expect(result.current.job).toEqual(j1)
  expect(result.current.events).toEqual([e1])

  jd.resolve(j2)
  ld.resolve([e1, e2])

  await waitFor(() => expect(result.current.refreshing).toBe(false))
  expect(result.current.job).toEqual(j2)
  expect(result.current.events).toEqual([e1, e2])
  expect(result.current.status).toBe('ready')
})

test('a failing refresh() keeps the snapshot, status failed, refreshing false', async () => {
  const j1 = job({ id: 9 })
  const e1 = ev({ id: 1 })

  vi.spyOn(api, 'getJob')
    .mockResolvedValueOnce(j1)
    .mockRejectedValueOnce(new Error('refresh failed'))
  vi.spyOn(api, 'getJobLog')
    .mockResolvedValueOnce([e1])
    .mockResolvedValueOnce([e1])

  const { result } = renderHook(() => useRunDetail('s', 9))
  await waitFor(() => expect(result.current.status).toBe('ready'))

  act(() => {
    result.current.refresh()
  })

  await waitFor(() => expect(result.current.status).toBe('failed'))
  expect(result.current.refreshing).toBe(false)
  expect(result.current.job).toEqual(j1)
  expect(result.current.events).toEqual([e1])
})

test('two refresh() calls resolved in reverse order show the second job (Review Focus 1)', async () => {
  const j1 = job({ id: 9, chunks_done: 1 })
  const j2 = job({ id: 9, chunks_done: 2 })
  const j3 = job({ id: 9, chunks_done: 3 })

  const jd1 = deferred<JobOut>()
  const ld1 = deferred<EventOut[]>()
  const jd2 = deferred<JobOut>()
  const ld2 = deferred<EventOut[]>()

  vi.spyOn(api, 'getJob')
    .mockResolvedValueOnce(j1)
    .mockReturnValueOnce(jd1.promise)
    .mockReturnValueOnce(jd2.promise)

  vi.spyOn(api, 'getJobLog')
    .mockResolvedValueOnce([])
    .mockReturnValueOnce(ld1.promise)
    .mockReturnValueOnce(ld2.promise)

  const { result } = renderHook(() => useRunDetail('s', 9))
  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.job?.chunks_done).toBe(1)

  act(() => {
    result.current.refresh()
  })
  act(() => {
    result.current.refresh()
  })

  // Reply 2 arrives first
  jd2.resolve(j3)
  ld2.resolve([ev({ id: 3 })])

  await waitFor(() => expect(result.current.job?.chunks_done).toBe(3))
  expect(result.current.events).toEqual([ev({ id: 3 })])

  // Reply 1 arrives last
  jd1.resolve(j2)
  ld1.resolve([ev({ id: 2 })])

  // Verify second job remains
  expect(result.current.job?.chunks_done).toBe(3)
  expect(result.current.events).toEqual([ev({ id: 3 })])
})

test('rerender from id 1 to id 2 gives job: null and loading at once, and when reply for id 2 arrives first and id 1 last only id 2 job is returned', async () => {
  const j1 = job({ id: 1 })
  const j2 = job({ id: 2 })
  const jd1 = deferred<JobOut>()
  const ld1 = deferred<EventOut[]>()
  const jd2 = deferred<JobOut>()
  const ld2 = deferred<EventOut[]>()

  vi.spyOn(api, 'getJob').mockImplementation((_slug, id) => {
    if (id === 1) return jd1.promise
    return jd2.promise
  })
  vi.spyOn(api, 'getJobLog').mockImplementation((_slug, id) => {
    if (id === 1) return ld1.promise
    return ld2.promise
  })

  const { result, rerender } = renderHook(({ id }) => useRunDetail('s', id), {
    initialProps: { id: 1 },
  })

  expect(result.current.status).toBe('loading')
  expect(result.current.job).toBeNull()

  // rerender with id 2 gives job: null and loading at once
  rerender({ id: 2 })
  expect(result.current.status).toBe('loading')
  expect(result.current.job).toBeNull()

  // Reply for id 2 arrives first
  jd2.resolve(j2)
  ld2.resolve([ev({ id: 20 })])

  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.job).toEqual(j2)
  expect(result.current.events).toEqual([ev({ id: 20 })])

  // Reply for id 1 arrives last
  jd1.resolve(j1)
  ld1.resolve([ev({ id: 10 })])

  // Only id 2's job remains
  expect(result.current.job).toEqual(j2)
  expect(result.current.events).toEqual([ev({ id: 20 })])
})

test('the same id under another slug does the same', async () => {
  const j1 = job({ id: 9, stage: 'draft' })
  const j2 = job({ id: 9, stage: 'review' })
  const jd1 = deferred<JobOut>()
  const ld1 = deferred<EventOut[]>()
  const jd2 = deferred<JobOut>()
  const ld2 = deferred<EventOut[]>()

  vi.spyOn(api, 'getJob').mockImplementation((slug) => {
    if (slug === 's1') return jd1.promise
    return jd2.promise
  })
  vi.spyOn(api, 'getJobLog').mockImplementation((slug) => {
    if (slug === 's1') return ld1.promise
    return ld2.promise
  })

  const { result, rerender } = renderHook(
    ({ slug }) => useRunDetail(slug, 9),
    { initialProps: { slug: 's1' } },
  )

  expect(result.current.status).toBe('loading')
  expect(result.current.job).toBeNull()

  // rerender with another slug gives job: null and loading at once
  rerender({ slug: 's2' })
  expect(result.current.status).toBe('loading')
  expect(result.current.job).toBeNull()

  // Reply for s2 arrives first
  jd2.resolve(j2)
  ld2.resolve([ev({ id: 92 })])

  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.job).toEqual(j2)
  expect(result.current.events).toEqual([ev({ id: 92 })])

  // Reply for s1 arrives last
  jd1.resolve(j1)
  ld1.resolve([ev({ id: 91 })])

  // Only s2's job remains
  expect(result.current.job).toEqual(j2)
  expect(result.current.events).toEqual([ev({ id: 92 })])
})

test('after a switch the previous run stays, flagged stale, until the next one arrives', async () => {
  const j1 = job({ id: 1 })
  const j2 = job({ id: 2 })
  const next = deferred<JobOut>()
  vi.spyOn(api, 'getJob').mockImplementation((_slug, id) => (id === 1 ? Promise.resolve(j1) : next.promise))
  vi.spyOn(api, 'getJobLog').mockResolvedValue([ev({ id: 10 })])

  const { result, rerender } = renderHook(({ id }) => useRunDetail('s', id), { initialProps: { id: 1 } })
  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.stale).toBe(false)

  rerender({ id: 2 })
  expect(result.current.job).toEqual(j1)
  expect(result.current.events).toEqual([ev({ id: 10 })])
  expect(result.current.stale).toBe(true)

  next.resolve(j2)
  await waitFor(() => expect(result.current.job).toEqual(j2))
  expect(result.current.stale).toBe(false)
})
