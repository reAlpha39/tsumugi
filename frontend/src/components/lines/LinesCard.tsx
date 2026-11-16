import { ChevronLeft } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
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

export function LinesCard(props: LinesCardProps) {
  const { slug, scope } = props
  // Remount per scope: returning to an earlier scope must not bring back its chips, counts or total.
  return <LinesCardBody key={JSON.stringify([slug, scope.fileId, scope.q, scope.narrowId, props.initialStatus ?? '', props.resetKey ?? 0])} {...props} />
}

function LinesCardBody({ slug, scope, title, subtitle, onClearSearch, initialStatus = '', backLabel, onBack, className = '', refreshKey = 0, children }: LinesCardProps) {
  const fileId = scope.q ? scope.narrowId : scope.fileId
  const [selected, setSelection] = useState({ status: initialStatus, problem: '' })
  const [result, setResult] = useState<{ counts?: LineCounts; failed?: boolean }>({})
  const [total, setTotal] = useState<{ key: string; value: number } | null>(null)
  const filters: LineFilters = {
    ...(fileId != null && { file_id: fileId }),
    ...(scope.q && { q: scope.q }),
    ...(selected.status && { status: selected.status }),
    ...(selected.problem === 'agent' ? { agent: true } : selected.problem ? { qc: selected.problem } : {}),
  }
  const filterKey = `${selected.status}|${selected.problem}`
  const reportTotal = (value: number) => setTotal({ key: filterKey, value })
  useEffect(() => {
    let current = true
    getLineCounts(slug, { ...(fileId != null && { file_id: fileId }), ...(scope.q && { q: scope.q }) }).then(
      counts => { if (current) setResult({ counts }) },
      () => { if (current) setResult((prev) => (prev.counts ? prev : { failed: true })) }, // a failed re-read keeps the counts shown
    )
    return () => { current = false }
  }, [slug, fileId, scope.q, refreshKey])
  const { counts, failed } = result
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
          <div className="min-w-0"><h2 className="font-semibold text-ink">{title}</h2><p className="mt-1 text-meta text-muted">{subtitle}</p></div>
          {scope.q && <button type="button" onClick={onClearSearch} className="text-meta text-indigo">Clear search</button>}
        </div>
        {counts ? <div data-layout-scroll className="mt-4 flex flex-col gap-4 max-[720px]:-mx-4 max-[720px]:flex-row max-[720px]:gap-3 max-[720px]:overflow-x-auto max-[720px]:px-4">
          <FilterChips className="max-[720px]:flex-nowrap" label="Status" chips={statuses} active={selected.status} disableEmpty onChange={status => setSelection({ ...selected, status: selected.status === status ? '' : status })} />
          <FilterChips className="max-[720px]:flex-nowrap" label="Problems" chips={problems} active={selected.problem} disableEmpty onChange={problem => setSelection({ ...selected, problem: selected.problem === problem ? '' : problem })} />
        </div> : <p className="mt-4 text-meta text-muted">{failed ? 'Could not load filter counts.' : 'Loading filter counts…'}</p>}
      </header>
      <div aria-hidden="true" className="grid grid-cols-[56px_minmax(0,1fr)_minmax(0,1fr)_20px] gap-6 border-b border-rule px-5 py-3 text-meta text-muted max-[720px]:hidden"><span>Line</span><span>Japanese</span><span>English</span><span /></div>
      {children(filters, reportTotal)}
      {shown === 0 && (selected.status || selected.problem) && <p className="px-5 py-4 text-body text-muted">No lines match. Clear a filter to see more lines.</p>}
      <footer className="flex flex-wrap justify-between gap-4 border-t border-rule px-5 py-4 text-meta text-muted max-[720px]:px-4">
        <span>{shown !== undefined && scopeTotal !== undefined ? `Showing ${shown.toLocaleString('en-US')} of ${scopeTotal.toLocaleString('en-US')} lines` : failed ? 'Line count unavailable' : 'Loading line count…'}</span><span className="max-[720px]:hidden">Click a line to edit it</span>
      </footer>
    </section>
  )
}
