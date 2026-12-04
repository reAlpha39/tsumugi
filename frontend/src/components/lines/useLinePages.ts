import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { getLines } from '../../services/api'
import type { LineOut, LinesParams } from '../../types'
import { isAgentChange } from './scriptsModel'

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
  const cached = useRef<Cache | null>(null) // the latest cache, for the offset of a page fetched later
  useEffect(() => {
    cached.current = cache
  }, [cache])

  const fetchPage = useCallback(
    async (page: number) => {
      const issued = requested.current
      try {
        const parsed = JSON.parse(filtersKey) as LineFilters
        // ponytail: rows an agent changes during a live run, and `q` matches on translation text an edit removes,
        // can still shift the window; the proper fix is keyset paging or a server-side id snapshot.
        const departed = [...(cached.current?.key === cacheKey ? cached.current.pages : [])]
          .filter(([earlier]) => earlier < page)
          .flatMap(([, rows]) => rows)
          .filter((row) => (parsed.status && row.status !== parsed.status) || (parsed.qc && row.qc_status !== parsed.qc)
            || (parsed.agent && !isAgentChange(row.last_stage))).length
        const offset = Math.max(0, page * PAGE_SIZE - departed) // rows the person moved out of the filter no longer count
        const { total, items } = await getLines(slug, { ...parsed, offset, limit: PAGE_SIZE })
        if (requested.current !== issued) return // the filters changed meanwhile; this answer is for the old ones
        setCache((prev) => {
          const pages = prev?.key === cacheKey ? prev.pages : new Map<number, LineOut[]>()
          // The list keeps its length: a later page's smaller total only reflects rows the person has since moved out.
          const kept = page > 0 && prev?.key === cacheKey ? prev.total : total
          return { key: cacheKey, total: kept, pages: new Map(pages).set(page, items) }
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

  /** Reads the pages already loaded again, keeping the rows on screen until the answers land (an assistant change). */
  const refetch = useCallback(() => {
    const held = cached.current?.key === cacheKey ? [...cached.current.pages.keys()] : []
    const pages = held.length ? held : [0]
    requested.current = new Set(pages)
    pages.forEach((page) => void fetchPage(page))
  }, [cacheKey, fetchPage])

  const live = cache?.key === cacheKey ? cache : null
  // The rows of the filters before stay on screen (busy) until page 0 of the new ones lands.
  const shown = live ?? cache
  const shownPages = shown?.pages
  const rows = useMemo(() => shownPages ? [...shownPages.entries()].sort(([a], [b]) => a - b).flatMap(([, page]) => page) : [], [shownPages])
  const rowAt = (index: number): LineOut | undefined => shown?.pages.get(Math.floor(index / PAGE_SIZE))?.[index % PAGE_SIZE]
  return { rows, total: shown?.total ?? 0, loaded: live !== null, busy: live === null && cache !== null, failed, rowAt, ensure, replace, refetch }
}
