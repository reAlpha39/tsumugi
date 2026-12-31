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

export type ReferenceView = 'home' | TabKey

/** Which page an address means. `item` or `filter` without a `tab` is an old Glossary link. */
export function referenceView(params: URLSearchParams): ReferenceView {
  const tab = params.get('tab')
  if (tab !== null) return isTab(tab) ? tab : 'home'
  return params.get('item') || params.get('filter') ? 'glossary' : 'home'
}

/** The address of a page, or of one item on it. */
export const referencePath = (slug: string, view: ReferenceView, item: string | null = null): string =>
  `/p/${slug}/reference${view === 'home' ? '' : `?${new URLSearchParams({ tab: view, ...(item && { item }) })}`}`

/** `?tab=characters&filter=waiting&item=e12`; `filter=all` is left out. */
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
      // The page is written out, so dropping the `item` or `filter` that implied it does not leave it.
      const view = k === 'tab' ? referenceView(current.current) : null
      const v = view === null ? current.current.get(k) : view === 'home' ? null : view
      if (v !== null) next.set(k, v)
    }
    if (value) next.set(key, value)
    return next
  }

  const rawFilter = params.get('filter')
  return {
    view: referenceView(params),
    filter: rawFilter && rawFilter !== 'all' ? rawFilter : null,
    item: params.get('item') || null,
    setTab: (tab: TabKey) => write(set('tab', tab, []), false),
    setFilter: (filter: string | null) => write(set('filter', filter === 'all' ? null : filter, ['tab']), true),
    setItem: (item: string | null, opts: { replace?: boolean } = {}) =>
      write(set('item', item, ['tab', 'filter']), opts.replace ?? false),
  }
}
