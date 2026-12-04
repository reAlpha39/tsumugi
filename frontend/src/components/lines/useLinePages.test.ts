import { act, renderHook, waitFor } from '@testing-library/react'
import * as api from '../../services/api'
import { line } from '../../test/factories'
import { useLinePages } from './useLinePages'

test('useLinePages fetches page 0 on mount, then pages of 200 on demand, cached', async () => {
  const get = vi.spyOn(api, 'getLines').mockResolvedValue({ total: 450, items: Array.from({ length: 200 }, (_, i) => line(i)) })
  const filters = {}
  const { result } = renderHook(() => useLinePages('s', filters))
  await waitFor(() => expect(result.current.total).toBe(450))
  expect(get).toHaveBeenNthCalledWith(1, 's', expect.objectContaining({ offset: 0, limit: 200 }))
  await act(() => result.current.ensure(250, 260))
  expect(get).toHaveBeenNthCalledWith(2, 's', expect.objectContaining({ offset: 200, limit: 200 }))
  await act(() => result.current.ensure(210, 220))
  expect(get).toHaveBeenCalledTimes(2)
})

test('a changed filter reads page 0 again and keeps the old rows until it lands', async () => {
  let answer!: (value: { total: number; items: ReturnType<typeof line>[] }) => void
  const get = vi.spyOn(api, 'getLines').mockImplementation(async (_s, params) =>
    params?.status
      ? new Promise((resolve) => { answer = resolve })
      : { total: 3, items: [line(0), line(1), line(2)] })
  const { result, rerender } = renderHook(({ filters }) => useLinePages('s', filters), { initialProps: { filters: {} } })
  await waitFor(() => expect(result.current.rowAt(2)).toBeDefined())
  rerender({ filters: { status: 'approved' } })
  expect(result.current.rowAt(2)?.id).toBe(2) // the old rows stay while the new ones load
  expect(result.current.total).toBe(3)
  expect(result.current.loaded).toBe(false)
  expect(result.current.busy).toBe(true)
  await act(async () => answer({ total: 1, items: [line(9)] }))
  expect(result.current.total).toBe(1)
  expect(result.current.rowAt(0)?.id).toBe(9)
  expect(result.current.rowAt(2)).toBeUndefined()
  expect(result.current.loaded).toBe(true)
  expect(result.current.busy).toBe(false)
  expect(get).toHaveBeenLastCalledWith('s', { status: 'approved', offset: 0, limit: 200 })
})

test('replace swaps one cached row and leaves the others', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(0), line(1)] })
  const { result } = renderHook(() => useLinePages('s', {}))
  await waitFor(() => expect(result.current.total).toBe(2))
  act(() => result.current.replace(line(1, { translation: 'EN1' })))
  expect(result.current.rowAt(1)?.translation).toBe('EN1')
  expect(result.current.rowAt(0)?.translation).toBeNull()
})

test('a later page skips the rows the person moved out of the filter, and the list keeps its length', async () => {
  const get = vi.spyOn(api, 'getLines').mockImplementation(async (_s, params) => ({
    total: params?.offset ? 445 : 450, // the server no longer counts the five approved rows
    items: Array.from({ length: 200 }, (_, i) => line((params?.offset ?? 0) + i)),
  }))
  const { result } = renderHook(() => useLinePages('s', { status: 'drafted' }))
  await waitFor(() => expect(result.current.total).toBe(450))
  act(() => {
    for (let id = 0; id < 5; id++) result.current.replace(line(id, { status: 'approved' }))
  })
  await act(() => result.current.ensure(250, 260))
  expect(get).toHaveBeenLastCalledWith('s', { status: 'drafted', offset: 195, limit: 200 })
  expect(result.current.total).toBe(450)
  expect(result.current.rowAt(250)?.id).toBe(195 + 50)
})

test('loaded rows are ordered and retain identity until cached pages change', async () => {
  vi.spyOn(api, 'getLines').mockImplementation(async (_slug, params) => ({ total: 401, items: [line(params?.offset ?? 0)] }))
  const { result, rerender } = renderHook(() => useLinePages('s', {}))
  await waitFor(() => expect(result.current.loaded).toBe(true))
  const first = result.current.rows
  rerender()
  expect(result.current.rows).toBe(first)
  await act(() => result.current.ensure(400, 400))
  await act(() => result.current.ensure(200, 200))
  expect(result.current.rows.map((row) => row.id)).toEqual([0, 200, 400])
})

test('under Agent changes, a later page skips the rows a person edited since', async () => {
  const get = vi.spyOn(api, 'getLines').mockImplementation(async (_s, params) => ({
    total: 450,
    items: Array.from({ length: 200 }, (_, i) => line((params?.offset ?? 0) + i, { last_stage: 'fluency' })),
  }))
  const { result } = renderHook(() => useLinePages('s', { agent: true }))
  await waitFor(() => expect(result.current.total).toBe(450))
  act(() => {
    for (let id = 0; id < 3; id++) result.current.replace(line(id, { last_stage: 'human' }))
  })
  await act(() => result.current.ensure(250, 260))
  expect(get).toHaveBeenLastCalledWith('s', { agent: true, offset: 197, limit: 200 })
})
