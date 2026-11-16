import { useEffect, useRef, useState, type ReactNode } from 'react'
import { getLineCounts } from '../../services/api'
import type { LineCounts } from '../../types'
import { FilterChips, type Chip } from '../common/FilterChips'
import type { LineFilters } from './useLinePages'

interface LinesCardProps {
  slug: string
  scope: { fileId: number | null; q: string; narrowId: number | null }
  title: string
  subtitle: string
  onClearSearch: () => void
  children: (filters: LineFilters, onTotalChange: (total: number) => void) => ReactNode
}

export function LinesCard({ slug, scope, title, subtitle, onClearSearch, children }: LinesCardProps) {
  const fileId = scope.q ? scope.narrowId : scope.fileId
  const scopeKey = JSON.stringify([slug, scope.fileId, scope.q, scope.narrowId])
  const [selection, setSelection] = useState({ scopeKey, status: '', problem: '' })
  const selected = selection.scopeKey === scopeKey ? selection : { scopeKey, status: '', problem: '' }
  const [result, setResult] = useState<{ key: string; counts?: LineCounts; failed?: boolean }>({ key: '' })
  const [total, setTotal] = useState<{ generation: number; value: number } | null>(null)
  const filters: LineFilters = {
    ...(fileId != null && { file_id: fileId }),
    ...(scope.q && { q: scope.q }),
    ...(selected.status && { status: selected.status }),
    ...(selected.problem === 'agent' ? { agent: true } : selected.problem ? { qc: selected.problem } : {}),
  }
  const filterKey = JSON.stringify([scopeKey, selected.status, selected.problem])
  const current = useRef({ key: filterKey, generation: 0 })
  if (current.current.key !== filterKey) current.current = { key: filterKey, generation: current.current.generation + 1 }
  const generation = current.current.generation
  const reportTotal = (value: number) => {
    if (current.current.generation === generation) setTotal({ generation, value })
  }
  useEffect(() => {
    let current = true
    getLineCounts(slug, { ...(fileId != null && { file_id: fileId }), ...(scope.q && { q: scope.q }) }).then(
      counts => { if (current) setResult({ key: scopeKey, counts }) },
      () => { if (current) setResult({ key: scopeKey, failed: true }) },
    )
    return () => { current = false }
  }, [slug, scopeKey, fileId, scope.q])
  const counts = result.key === scopeKey ? result.counts : undefined
  const failed = result.key === scopeKey && result.failed
  const statuses: Chip[] = [
    ['untranslated', 'Untranslated'], ['drafted', 'Drafted'], ['accepted', 'Accepted'],
    ['reviewed', 'Edited'], ['approved', 'Approved'],
    ...((counts?.status.orphaned ?? 0) > 0 ? [['orphaned', 'Orphaned']] : []),
  ].map(([key, label]) => ({ key, label, count: counts?.status[key as keyof LineCounts['status']] ?? 0 }))
  const problems: Chip[] = [
    { key: 'warning', label: 'Warnings', count: counts?.qc.warning ?? 0, tone: 'ochre' },
    { key: 'error', label: 'Errors', count: counts?.qc.error ?? 0, tone: 'crimson' },
    { key: 'agent', label: 'Agent changes', count: counts?.agent ?? 0 },
  ]
  const shown = total?.generation === generation ? total.value : undefined
  const scopeTotal = selected.status === 'orphaned' ? counts?.status.orphaned ?? 0 : counts?.total
  return (
    <section className="min-w-0 overflow-hidden rounded-[10px] border border-rule bg-surface">
      <header className="border-b border-rule p-5">
        <div className="flex items-start justify-between gap-4">
          <div><h2 className="font-semibold text-ink">{title}</h2><p className="mt-1 text-meta text-muted">{subtitle}</p></div>
          {scope.q && <button type="button" onClick={onClearSearch} className="text-meta text-indigo">Clear search</button>}
        </div>
        {counts ? <div className="mt-4 flex flex-col gap-4">
          <FilterChips label="Status" chips={statuses} active={selected.status} disableEmpty onChange={status => setSelection({ ...selected, status: selected.status === status ? '' : status })} />
          <FilterChips label="Problems" chips={problems} active={selected.problem} disableEmpty onChange={problem => setSelection({ ...selected, problem: selected.problem === problem ? '' : problem })} />
        </div> : <p className="mt-4 text-meta text-muted">{failed ? 'Could not load filter counts.' : 'Loading filter counts…'}</p>}
      </header>
      <div aria-hidden="true" className="hidden grid-cols-[56px_minmax(0,1fr)_minmax(0,1fr)_20px] gap-6 border-b border-rule px-5 py-3 text-meta text-muted md:grid"><span>Line</span><span>Japanese</span><span>English</span><span /></div>
      {children(filters, reportTotal)}
      {shown === 0 && (selected.status || selected.problem) && <p className="px-5 py-4 text-body text-muted">No lines match. Clear a filter to see more lines.</p>}
      <footer className="flex flex-wrap justify-between gap-4 border-t border-rule px-5 py-4 text-meta text-muted">
        <span>{shown !== undefined && scopeTotal !== undefined ? `Showing ${shown.toLocaleString('en-US')} of ${scopeTotal.toLocaleString('en-US')} lines` : failed ? 'Line count unavailable' : 'Loading line count…'}</span><span>Click a line to edit it</span>
      </footer>
    </section>
  )
}
