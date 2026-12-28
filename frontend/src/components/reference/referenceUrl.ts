import { useLayoutEffect, useRef } from 'react'
import { useSearchParams } from 'react-router'
import type { ReferenceState } from '../../types'

const TABS = ['glossary', 'characters', 'style-guide', 'audit', 'routes'] as const
export type TabKey = (typeof TABS)[number]

/** What is waiting in a tab. Routes has no proposals, so no count. */
export const TAB_COUNT: Partial<Record<TabKey, keyof ReferenceState['tabs']>> = {
  glossary: 'glossary',
  characters: 'characters',
  'style-guide': 'style_guide',
  audit: 'audit',
}

/** What the page hands every tab component. */
export interface TabProps {
  slug: string
  /** Bumps on each poll tick, after a header action and after an assistant change. */
  reloadKey: number
  /** The tab wrote something: the page re-reads its state and the shell. */
  onChanged: () => void
  /** After a write succeeds, call `onDirtyChange(false)` before `setItem` or `setTab`. */
  onDirtyChange: (dirty: boolean) => void
}

const isTab = (value: string | null): value is TabKey => TABS.some((t) => t === value)

/** `?tab=characters&filter=waiting&item=e12`; `tab=glossary` and `filter=all` are left out. */
export function useReferenceUrl() {
  const [params, setParams] = useSearchParams()
  // The committed params, and the params just written, which count only until the end of the tick: two updates
  // in one event both land, but a navigation the guard blocks leaves nothing stale behind.
  const latest = useRef(params)
  const pending = useRef<URLSearchParams | null>(null)
  useLayoutEffect(() => {
    latest.current = params
    pending.current = null
  }, [params])
  const current = { get current() { return pending.current ?? latest.current } }

  function write(next: URLSearchParams, replace: boolean) {
    pending.current = next
    queueMicrotask(() => {
      pending.current = null
    })
    setParams(next, { replace })
  }

  function set(key: string, value: string | null, keep: string[]) {
    const next = new URLSearchParams()
    for (const k of keep) {
      const v = current.current.get(k)
      if (v !== null && (k !== 'tab' || isTab(v))) next.set(k, v)
    }
    if (value) next.set(key, value)
    return next
  }

  const rawTab = params.get('tab')
  const rawFilter = params.get('filter')
  return {
    tab: isTab(rawTab) ? rawTab : ('glossary' as TabKey),
    filter: rawFilter && rawFilter !== 'all' ? rawFilter : null,
    item: params.get('item') || null,
    setTab: (tab: TabKey) => write(set('tab', tab === 'glossary' ? null : tab, []), false),
    setFilter: (filter: string | null) => write(set('filter', filter === 'all' ? null : filter, ['tab']), true),
    setItem: (item: string | null, opts: { replace?: boolean } = {}) =>
      write(set('item', item, ['tab', 'filter']), opts.replace ?? false),
  }
}
