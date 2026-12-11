import { useSearchParams } from 'react-router'
import { ENGINE_LABELS, naturalDir, SORTS, STATUS_TABS, type SortDir, type SortKey, type StatusFilter } from './projectList'

export interface ListFilters {
  q: string
  status: StatusFilter
  engine: string
  sort: SortKey
  /** Left out of the address when it is the sort's natural direction. */
  dir: SortDir
}

const DEFAULTS: ListFilters = { q: '', status: 'all', engine: '', sort: 'recent', dir: naturalDir('recent') }
const KEYS = Object.keys(DEFAULTS) as (keyof ListFilters)[]

export interface UseListFilters extends ListFilters {
  /** 1-based page of the list; not one of the filters, so any filter change drops it. */
  page: number
  set: (next: Partial<ListFilters>) => void
  setPage: (page: number) => void
  clear: () => void
}

/** Search, status, engine and sort of the projects list, kept in the URL query. Defaults are left out. */
export function useListFilters(): UseListFilters {
  const [params, setParams] = useSearchParams()
  const status = params.get('status') as StatusFilter
  const asked = params.get('sort') as SortKey
  const sort = SORTS.some((s) => s.key === asked) ? asked : DEFAULTS.sort
  const engine = params.get('engine') ?? ''
  const dir = params.get('dir')
  const current: ListFilters = {
    q: params.get('q') ?? '',
    status: STATUS_TABS.some((t) => t.key === status) ? status : DEFAULTS.status,
    engine: Object.hasOwn(ENGINE_LABELS, engine) ? engine : DEFAULTS.engine,
    sort,
    dir: dir === 'asc' || dir === 'desc' ? dir : naturalDir(sort),
  }

  function set(next: Partial<ListFilters>) {
    // A new sort starts in its natural direction unless a direction comes with it.
    const merged = { ...current, ...('sort' in next && !('dir' in next) ? { dir: naturalDir(next.sort ?? current.sort) } : {}), ...next }
    const defaults = { ...DEFAULTS, dir: naturalDir(merged.sort) }
    const out = new URLSearchParams()
    for (const key of KEYS) if (merged[key] !== defaults[key]) out.set(key, merged[key])
    // Each keystroke in the search box is not a history entry.
    setParams(out, { replace: 'q' in next })
  }

  function setPage(page: number) {
    const out = new URLSearchParams(params)
    if (page > 1) out.set('page', String(page))
    else out.delete('page')
    setParams(out)
  }

  const page = /^[1-9]\d*$/.test(params.get('page') ?? '') ? Number(params.get('page')) : 1
  return { ...current, page, set, setPage, clear: () => set(DEFAULTS) }
}
