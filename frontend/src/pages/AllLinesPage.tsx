import { useState } from 'react'
import { FilterBar } from '../components/lines/FilterBar'
import { LineGrid } from '../components/lines/LineGrid'
import type { LineFilters } from '../components/lines/useLinePages'

/** Every line of the project, for spot-checking and fixing by hand. */
export function AllLinesPage({ slug }: { slug: string }) {
  const [filters, setFilters] = useState<LineFilters>({})
  return (
    <div className="flex h-full flex-col bg-surface">
      <div className="flex flex-col gap-3 border-b border-rule px-4 py-4">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="text-page font-semibold">All lines</h2>
          <p className="text-meta text-muted">Ctrl+Enter approve and next, Alt+Up / Down move, Alt+R re-translate</p>
        </div>
        <FilterBar slug={slug} filters={filters} onChange={(patch) => setFilters((prev) => ({ ...prev, ...patch }))} />
      </div>
      <div className="min-h-0 flex-1">
        <LineGrid slug={slug} filters={filters} />
      </div>
    </div>
  )
}
