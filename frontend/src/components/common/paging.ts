export const PAGE_SIZES = [10, 25, 50, 100] as const
export const DEFAULT_PAGE_SIZE = 25

export interface Page<T> {
  rows: T[]
  page: number
  pages: number
  /** 1-based positions of the first and last row shown; both 0 when there is none. */
  first: number
  last: number
}

/** One page of the list. A page past the end shows the last page, one below 1 the first. */
export function pageOf<T>(items: T[], page: number, size: number): Page<T> {
  const pages = Math.max(1, Math.ceil(items.length / size))
  const current = Math.min(Math.max(1, page), pages)
  const start = (current - 1) * size
  const rows = items.slice(start, start + size)
  return { rows, page: current, pages, first: rows.length ? start + 1 : 0, last: start + rows.length }
}

const WINDOW = 5

/** The page numbers the pager shows around `page`, and whether pages lie hidden before or after them. */
export function pageWindow(page: number, pages: number): { pages: number[]; before: boolean; after: boolean } {
  const start = Math.max(1, Math.min(page - Math.floor(WINDOW / 2), pages - WINDOW + 1))
  const end = Math.min(pages, start + WINDOW - 1)
  return { pages: Array.from({ length: end - start + 1 }, (_, i) => start + i), before: start > 1, after: end < pages }
}
