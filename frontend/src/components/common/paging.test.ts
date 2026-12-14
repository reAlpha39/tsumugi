import { describe, expect, test } from 'vitest'
import { pageOf, pageWindow } from './paging'

describe('pageOf', () => {
  const items = Array.from({ length: 40 }, (_, i) => i + 1)

  test('slices one page and reports its 1-based range', () => {
    expect(pageOf(items, 2, 25)).toEqual({ rows: items.slice(25), page: 2, pages: 2, first: 26, last: 40 })
  })

  test('a page past the end shows the last page', () => {
    expect(pageOf(items, 5, 25).page).toBe(2)
  })

  test('a page below 1 shows page 1', () => {
    expect(pageOf(items, 0, 25)).toMatchObject({ page: 1, first: 1, last: 25 })
  })

  test('an empty list is one empty page', () => {
    expect(pageOf([], 3, 25)).toEqual({ rows: [], page: 1, pages: 1, first: 0, last: 0 })
  })
})

describe('pageWindow', () => {
  test('centres five pages on the current one, with gaps on both sides', () => {
    expect(pageWindow(5, 10)).toEqual({ pages: [3, 4, 5, 6, 7], before: true, after: true })
  })
  test('starts at 1 near the start', () => {
    expect(pageWindow(2, 10)).toEqual({ pages: [1, 2, 3, 4, 5], before: false, after: true })
  })
  test('ends at the last page near the end', () => {
    expect(pageWindow(10, 10)).toEqual({ pages: [6, 7, 8, 9, 10], before: true, after: false })
  })
  test('shows every page when there are five or fewer', () => {
    expect(pageWindow(2, 3)).toEqual({ pages: [1, 2, 3], before: false, after: false })
    expect(pageWindow(1, 1)).toEqual({ pages: [1], before: false, after: false })
  })
})
