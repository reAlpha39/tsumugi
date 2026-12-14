import { act, renderHook } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { usePageSize } from './usePageSize'

const KEY = 'tsumugi.projects.pageSize'

afterEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
})

test('starts at 25', () => {
  expect(renderHook(() => usePageSize(KEY)).result.current[0]).toBe(25)
})

test('a chosen size is kept for the next visit', () => {
  const { result } = renderHook(() => usePageSize(KEY))
  act(() => result.current[1](50))
  expect(result.current[0]).toBe(50)
  expect(localStorage.getItem(KEY)).toBe('50')
  expect(renderHook(() => usePageSize(KEY)).result.current[0]).toBe(50)
})

test('a stored size that is not one of the choices reads 25', () => {
  localStorage.setItem(KEY, '7')
  expect(renderHook(() => usePageSize(KEY)).result.current[0]).toBe(25)
  localStorage.setItem(KEY, 'abc')
  expect(renderHook(() => usePageSize(KEY)).result.current[0]).toBe(25)
})

test('a browser that refuses storage still pages, at 25', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('denied')
  })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('denied')
  })
  const { result } = renderHook(() => usePageSize(KEY))
  expect(result.current[0]).toBe(25)
  act(() => result.current[1](10))
  expect(result.current[0]).toBe(10)
})

test("keeps each list's size under its own key", () => {
  const a = renderHook(() => usePageSize('a'))
  act(() => a.result.current[1](50))
  expect(renderHook(() => usePageSize('b')).result.current[0]).toBe(25)
  expect(localStorage.getItem('a')).toBe('50')
})
