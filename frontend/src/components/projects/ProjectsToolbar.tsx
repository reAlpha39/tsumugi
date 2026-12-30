import { Search, X } from 'lucide-react'
import type { JSX, RefObject } from 'react'
import { ENGINE_LABELS, SORTS, STATUS_TABS, type SortKey, type StatusFilter } from './projectList'
import type { UseListFilters } from './useListFilters'
import { SELECT } from '../common/controls'

interface ProjectsToolbarProps {
  /** Null while the list loads: the filters stand without a count. */
  counts: Record<StatusFilter, number> | null
  filters: UseListFilters
  searchRef: RefObject<HTMLInputElement | null>
}

export function ProjectsToolbar({ counts, filters, searchRef }: ProjectsToolbarProps): JSX.Element {
  const { q, status, engine, sort, set } = filters
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-rule px-4 py-3">
      <div className="relative min-w-60 flex-1">
        <Search size={16} aria-hidden="true" className="absolute left-2 top-1/2 -translate-y-1/2 text-muted" />
        <input
          ref={searchRef}
          type="search"
          aria-label="Search projects"
          placeholder="Search title, developer or folder"
          value={q}
          onChange={(e) => set({ q: e.target.value })}
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              e.preventDefault()
              set({ q: '' })
            }
          }}
          className="h-8 w-full rounded-control border border-field bg-input pl-7.5 pr-8 text-body text-ink [&::-webkit-search-cancel-button]:appearance-none"
        />
        {q ? <button type="button" aria-label="Clear search" onClick={() => { set({ q: '' }); searchRef.current?.focus() }} className="absolute right-2 top-1/2 flex h-5 w-5 -translate-y-1/2 items-center justify-center rounded text-muted hover:text-ink"><X size={16} aria-hidden="true" /></button> : <kbd aria-hidden="true" className="absolute right-2 top-1/2 inline-flex h-5 -translate-y-1/2 items-center justify-center rounded border border-rule bg-paper px-1.5 text-meta leading-none text-muted">/</kbd>}
      </div>
      <div className="ml-auto grid w-[min(100%,23rem)] grid-cols-2 gap-2 max-[720px]:ml-0 max-[720px]:w-full max-[720px]:grid-cols-3">
        <select aria-label="Status" value={status} onChange={(e) => set({ status: e.target.value as StatusFilter })} className={`${SELECT} w-full min-w-0`}>
          {STATUS_TABS.filter((t) => t.key === 'all' || t.key === status || (counts?.[t.key] ?? 0) > 0).map((t) => (
            <option key={t.key} value={t.key}>{counts ? `${t.label} ${counts[t.key]}` : t.label}</option>
          ))}
        </select>
        <select aria-label="Engine" value={engine} onChange={(e) => set({ engine: e.target.value })} className={`${SELECT} w-full min-w-0`}>
          <option value="">All engines</option>
          {Object.entries(ENGINE_LABELS).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </select>
        <select aria-label="Sort" value={sort} onChange={(e) => set({ sort: e.target.value as SortKey })} className={`${SELECT} w-full min-w-0 min-[720px]:hidden`}>
          {SORTS.map((s) => (
            <option key={s.key} value={s.key}>{s.label}</option>
          ))}
        </select>
      </div>
    </div>
  )
}
