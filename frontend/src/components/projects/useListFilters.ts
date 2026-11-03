import { useSearchParams } from 'react-router'
import { ENGINE_LABELS, SORTS, STATUS_TABS, type SortKey, type StatusFilter } from './projectList'

export interface ListFilters {
  q: string
  status: StatusFilter
  engine: string
  sort: SortKey
}

const DEFAULTS: ListFilters = { q: '', status: 'all', engine: '', sort: 'recent' }
const KEYS = Object.keys(DEFAULTS) as (keyof ListFilters)[]

export interface UseListFilters extends ListFilters {
  set: (next: Partial<ListFilters>) => void
  clear: () => void
}

/** Search, status, engine and sort of the projects list, kept in the URL query. Defaults are left out. */
export function useListFilters(): UseListFilters {
  const [params, setParams] = useSearchParams()
  const status = params.get('status') as StatusFilter
  const sort = params.get('sort') as SortKey
  const engine = params.get('engine') ?? ''
  const current: ListFilters = {
    q: params.get('q') ?? '',
    status: STATUS_TABS.some((t) => t.key === status) ? status : DEFAULTS.status,
    engine: Object.hasOwn(ENGINE_LABELS, engine) ? engine : DEFAULTS.engine,
    sort: SORTS.some((s) => s.key === sort) ? sort : DEFAULTS.sort,
  }

  function set(next: Partial<ListFilters>) {
    const merged = { ...current, ...next }
    const out = new URLSearchParams()
    for (const key of KEYS) if (merged[key] !== DEFAULTS[key]) out.set(key, merged[key])
    // Each keystroke in the search box is not a history entry.
    setParams(out, { replace: 'q' in next })
  }

  return { ...current, set, clear: () => set(DEFAULTS) }
}
