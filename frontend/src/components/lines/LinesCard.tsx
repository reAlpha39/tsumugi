import { ChevronLeft } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { getLineCounts } from '../../services/api'
import type { LineCounts } from '../../types'
import { FilterChips, type Chip } from '../common/FilterChips'
import type { LineFilters } from './useLinePages'
import { NoticeBox } from '../common/NoticeBox'

interface LinesCardProps {
  slug: string
  scope: { fileId: number | null; q: string; narrowId: number | null }
  title: string
  subtitle: string
  onClearSearch: () => void
  /** The status chip a new scope starts with (Orphaned, for a link to an orphan). */
  initialStatus?: string
  /** The phone's back link to the scene card: its text, and what it does. */
  backLabel?: string
  onBack?: () => void
  className?: string
  /** A new value reads the counts again (after a save), keeping the chips and the counts on screen meanwhile. */
  refreshKey?: number
  /** A new value starts the card over (chips cleared), as a link to a line in the same scene needs. */
  resetKey?: number
  children: (filters: LineFilters, onTotalChange: (total: number) => void) => ReactNode
}

export function LinesCard({ slug, scope, title, subtitle, onClearSearch, initialStatus = '', backLabel, onBack, className = '', refreshKey = 0, resetKey = 0, children }: LinesCardProps) {
  const fileId = scope.q ? scope.narrowId : scope.fileId
  // The card is not remounted for another scope, so its chips and counts stay on screen until the new ones arrive. The
  // chosen filters belong to a scope: returning to an earlier one must not bring them back.
  const scopeKey = JSON.stringify([slug, scope.fileId, scope.q, scope.narrowId, initialStatus, resetKey])
  const [selected, setSelection] = useState({ status: initialStatus, problem: '' })
  const [selectedFor, setSelectedFor] = useState(scopeKey)
  if (selectedFor !== scopeKey) {
    setSelectedFor(scopeKey)
    setSelection({ status: initialStatus, problem: '' })
  }
  const [result, setResult] = useState<{ key?: string; counts?: LineCounts; failed?: boolean }>({})
  const [total, setTotal] = useState<{ key: string; value: number } | null>(null)
  const filters: LineFilters = {
    ...(fileId != null && { file_id: fileId }),
    ...(scope.q && { q: scope.q }),
    ...(selected.status && { status: selected.status }),
    ...(selected.problem === 'agent' ? { agent: true } : selected.problem ? { qc: selected.problem } : {}),
  }
  const filterKey = `${scopeKey}|${selected.status}|${selected.problem}`
  const currentKey = useRef(filterKey)
  useEffect(() => { currentKey.current = filterKey })
  const reportTotal = (value: number) => { if (currentKey.current === filterKey) setTotal({ key: filterKey, value }) } // a grid of another scope may still answer
  const countsKey = JSON.stringify([slug, fileId ?? null, scope.q])
  useEffect(() => {
    let current = true
    getLineCounts(slug, { ...(fileId != null && { file_id: fileId }), ...(scope.q && { q: scope.q }) }).then(
      counts => { if (current) setResult({ key: countsKey, counts }) },
      () => { if (current) setResult((prev) => (prev.key === countsKey && prev.counts ? prev : { key: countsKey, failed: true })) }, // a failed re-read keeps the counts shown
    )
    return () => { current = false }
  }, [slug, fileId, scope.q, refreshKey, countsKey])
  const { counts } = result
  const failed = result.failed && result.key === countsKey
  const countsBusy = counts !== undefined && result.key !== countsKey // another scope's counts, until its own land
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
  const shown = total?.key === filterKey ? total.value : undefined
  const scopeTotal = selected.status === 'orphaned' ? counts?.status.orphaned ?? 0 : counts?.total
  return (
    <section aria-label="Lines" className={`flex min-h-0 min-w-0 flex-col overflow-hidden rounded-card border border-rule bg-surface ${className}`}>
      <header className="border-b border-rule p-5 max-[720px]:p-4">
        {onBack && (
          <button type="button" aria-label="Back to scenes" onClick={onBack} className="mb-1 hidden items-center gap-1 text-meta text-indigo max-[720px]:inline-flex">
            <ChevronLeft size={14} aria-hidden="true" />{backLabel}
          </button>
        )}
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0"><h2 className="font-semibold text-ink">{title}</h2>{subtitle && <p className="mt-1 text-meta text-muted">{subtitle}</p>}</div>
          {scope.q && <button type="button" onClick={onClearSearch} className="text-meta text-indigo">Clear search</button>}
        </div>
        {counts ? <div data-layout-scroll aria-busy={countsBusy || undefined} className={`mt-4 ${countsBusy ? 'opacity-55' : ''} flex flex-col gap-4 max-[720px]:-mx-4 max-[720px]:flex-row max-[720px]:gap-3 max-[720px]:overflow-x-auto max-[720px]:px-4`}>
          <FilterChips className="max-[720px]:flex-nowrap" label="Status" chips={statuses} active={selected.status} disableEmpty onChange={status => setSelection({ ...selected, status: selected.status === status ? '' : status })} />
          <FilterChips className="max-[720px]:flex-nowrap" label="Problems" chips={problems} active={selected.problem} disableEmpty onChange={problem => setSelection({ ...selected, problem: selected.problem === problem ? '' : problem })} />
        </div> : failed ? <NoticeBox tone="error" className="mt-4">Could not load filter counts.</NoticeBox> : <p className="shown-late mt-4 text-meta text-muted">Loading filter counts…</p>}
      </header>
      <div aria-hidden="true" className="grid grid-cols-[56px_minmax(0,1fr)_minmax(0,1fr)_20px] gap-6 border-b border-rule px-5 py-3 text-meta text-muted max-[720px]:hidden"><span>Line</span><span>Japanese</span><span>English</span><span /></div>
      {/* oxlint-disable-next-line react/refs -- reportTotal reads the ref only when the grid calls it */}
      {children(filters, reportTotal)}
      {shown === 0 && (selected.status || selected.problem) && <p className="px-5 py-4 text-body text-muted">No lines match. Clear a filter to see more lines.</p>}
      <footer className="flex flex-wrap justify-between gap-4 border-t border-rule px-5 py-4 text-meta text-muted max-[720px]:px-4">
        {total !== null && scopeTotal !== undefined ? <span>{`Showing ${total.value.toLocaleString('en-US')} of ${scopeTotal.toLocaleString('en-US')} lines`}</span>
          : failed ? <span>Line count unavailable</span> : <span key="loading" className="shown-late">Loading line count…</span>}
      </footer>
    </section>
  )
}
