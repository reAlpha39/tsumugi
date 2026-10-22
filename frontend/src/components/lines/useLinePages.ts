import { useCallback, useEffect, useRef, useState } from 'react'
import { getLines } from '../../services/api'
import type { LineOut, LinesParams } from '../../types'

export const PAGE_SIZE = 200

export type LineFilters = Omit<LinesParams, 'offset' | 'limit' | 'needs_you'>

interface Cache {
  key: string
  total: number
  pages: ReadonlyMap<number, LineOut[]>
}

/**
 * The lines of one filter set, fetched in pages of 200 as the grid scrolls. The cache belongs to the serialized
 * filters (never to the object identity); a change drops it and reads page 0 again.
 */
export function useLinePages(slug: string, filters: LineFilters) {
  const filtersKey = JSON.stringify(filters)
  const cacheKey = `${slug}|${filtersKey}`
  const [cache, setCache] = useState<Cache | null>(null)
  const [failed, setFailed] = useState(false)
  const requested = useRef(new Set<number>()) // pages asked for under the current key; replaced when the key changes

  const fetchPage = useCallback(
    async (page: number) => {
      const issued = requested.current
      try {
        const params = { ...(JSON.parse(filtersKey) as LineFilters), offset: page * PAGE_SIZE, limit: PAGE_SIZE }
        const { total, items } = await getLines(slug, params)
        if (requested.current !== issued) return // the filters changed meanwhile; this answer is for the old ones
        setCache((prev) => {
          const pages = prev?.key === cacheKey ? prev.pages : new Map<number, LineOut[]>()
          return { key: cacheKey, total, pages: new Map(pages).set(page, items) }
        })
        setFailed(false)
      } catch {
        if (requested.current !== issued) return
        issued.delete(page) // a later scroll may try again
        setFailed(true)
      }
    },
    [slug, filtersKey, cacheKey],
  )

  useEffect(() => {
    requested.current = new Set([0])
    // oxlint-disable-next-line react/set-state-in-effect -- reads page 0 of the new filters; the state is set after the fetch
    void fetchPage(0)
  }, [fetchPage])

  const ensure = useCallback(
    async (start: number, end: number) => {
      const missing: number[] = []
      for (let page = Math.floor(start / PAGE_SIZE); page <= Math.floor(end / PAGE_SIZE); page++) {
        if (!requested.current.has(page)) {
          requested.current.add(page)
          missing.push(page)
        }
      }
      await Promise.all(missing.map(fetchPage))
    },
    [fetchPage],
  )

  const replace = useCallback((line: LineOut) => {
    setCache((prev) => {
      if (!prev) return prev
      for (const [page, items] of prev.pages) {
        if (items.some((item) => item.id === line.id)) {
          const next = items.map((item) => (item.id === line.id ? line : item))
          return { ...prev, pages: new Map(prev.pages).set(page, next) }
        }
      }
      return prev
    })
  }, [])

  const live = cache?.key === cacheKey ? cache : null
  const rowAt = (index: number): LineOut | undefined => live?.pages.get(Math.floor(index / PAGE_SIZE))?.[index % PAGE_SIZE]
  return { total: live?.total ?? 0, loaded: live !== null, failed, rowAt, ensure, replace }
}
