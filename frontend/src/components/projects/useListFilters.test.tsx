import { act, renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, useLocation } from 'react-router'
import { expect, test } from 'vitest'
import { useListFilters } from './useListFilters'

function at(entry: string) {
  const wrapper = ({ children }: { children: ReactNode }) => <MemoryRouter initialEntries={[entry]}>{children}</MemoryRouter>
  return renderHook(() => ({ filters: useListFilters(), search: useLocation().search }), { wrapper })
}

test('reads the page from the address', () => {
  expect(at('/?page=3&q=a').result.current.filters.page).toBe(3)
})

test('a page that is not a positive whole number reads 1', () => {
  for (const bad of ['abc', '0', '-1', '2.5', '']) expect(at(`/?page=${bad}`).result.current.filters.page).toBe(1)
})

test('changing a filter or the sort goes back to page 1', () => {
  const { result } = at('/?page=3&q=a')
  act(() => result.current.filters.set({ sort: 'title' }))
  expect(result.current.search).toBe('?q=a&sort=title')
})

test('setPage keeps the filters and leaves page 1 out of the address', () => {
  const { result } = at('/?q=a')
  act(() => result.current.filters.setPage(2))
  expect(result.current.search).toBe('?q=a&page=2')
  act(() => result.current.filters.setPage(1))
  expect(result.current.search).toBe('?q=a')
})

test('dir reads from the address, and an invalid or missing dir is the natural one', () => {
  expect(at('/?sort=title&dir=desc').result.current.filters.dir).toBe('desc')
  expect(at('/?sort=title&dir=bogus').result.current.filters.dir).toBe('asc')
  expect(at('/?sort=lines').result.current.filters.dir).toBe('desc')
  expect(at('/').result.current.filters.dir).toBe('desc')
})

test('dir is left out of the address when it is the natural one', () => {
  const { result } = at('/?sort=title&dir=desc')
  act(() => result.current.filters.set({ dir: 'asc' }))
  expect(result.current.search).toBe('?sort=title')
})

test('flipping dir goes back to page 1', () => {
  const { result } = at('/?sort=title&page=3')
  act(() => result.current.filters.set({ dir: 'desc' }))
  expect(result.current.search).toBe('?sort=title&dir=desc')
})

test('picking another sort drops an earlier dir', () => {
  const { result } = at('/?sort=title&dir=desc')
  act(() => result.current.filters.set({ sort: 'lines' }))
  expect(result.current.search).toBe('?sort=lines')
  expect(result.current.filters.dir).toBe('desc')
})
