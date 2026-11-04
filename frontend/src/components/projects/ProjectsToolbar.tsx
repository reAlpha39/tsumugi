import { Search } from 'lucide-react'
import type { JSX, RefObject } from 'react'
import { ENGINE_LABELS, SORTS, STATUS_TABS, type SortKey, type StatusFilter } from './projectList'
import type { UseListFilters } from './useListFilters'

const SELECT = 'h-8 rounded-control border border-rule bg-input py-1 pl-2 pr-8 text-body text-ink disabled:cursor-not-allowed disabled:opacity-55'

interface ProjectsToolbarProps {
  counts: Record<StatusFilter, number>
  filters: UseListFilters
  searchRef: RefObject<HTMLInputElement | null>
}

export function ProjectsToolbar({ counts, filters, searchRef }: ProjectsToolbarProps): JSX.Element {
  const { q, status, engine, sort, set } = filters
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-rule px-4 py-3">
      <div className="relative min-w-60 max-w-90 flex-1 max-[720px]:max-w-none">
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
          className="h-8 w-full rounded-control border border-rule bg-input pl-7.5 pr-13 text-body text-ink"
        />
        {!q && <kbd aria-hidden="true" className="absolute right-2 top-1/2 inline-flex h-5 -translate-y-1/2 items-center justify-center rounded border border-rule bg-paper px-1.5 text-meta leading-none text-muted">/</kbd>}
      </div>
      <div role="group" aria-label="Status" className="inline-flex flex-wrap gap-1">
        {STATUS_TABS.filter((t) => t.key === 'all' || t.key === status || counts[t.key] > 0).map((t) => (
          <button
            key={t.key}
            type="button"
            aria-pressed={status === t.key}
            onClick={() => set({ status: t.key })}
            className={`rounded-full px-2.5 py-1 text-meta focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo ${status === t.key ? 'bg-indigo-tint font-medium text-indigo' : 'text-muted hover:bg-paper hover:text-ink'}`}
          >
            {t.label} <span className="opacity-75">{counts[t.key]}</span>
          </button>
        ))}
      </div>
      <div className="flex gap-2 min-[720px]:ml-auto max-[720px]:w-full">
        <select aria-label="Engine" value={engine} onChange={(e) => set({ engine: e.target.value })} className={`${SELECT} max-[720px]:flex-1`}>
          <option value="">All engines</option>
          {Object.entries(ENGINE_LABELS).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </select>
        <select aria-label="Sort" value={sort} onChange={(e) => set({ sort: e.target.value as SortKey })} className={`${SELECT} max-[720px]:flex-1`}>
          {SORTS.map((s) => (
            <option key={s.key} value={s.key}>{s.label}</option>
          ))}
        </select>
      </div>
    </div>
  )
}
