import { ChevronLeft } from 'lucide-react'
import { useMemo, useState, type JSX } from 'react'
import { getAudit } from '../../services/api'
import type { AuditProposal } from '../../types'
import { useAssistantFocus } from '../assistant/assistantContext'
import { buildAuditRows, filterAuditRows, findAuditRow, type AuditFilter } from './auditRows'
import { AuditList } from './AuditList'
import { Pair } from './CharacterFacts'
import { useReferenceUrl, type TabProps } from './referenceUrl'
import { useHeldRow, useTabData } from './useTabData'

const FILTERS: AuditFilter[] = ['all', 'waiting', 'accepted', 'declined', 'rejected']
const isFilter = (value: string | null): value is AuditFilter => FILTERS.some((f) => f === value)

const load = (slug: string): Promise<AuditProposal[]> => getAudit(slug).then((a) => a.items)
const idsOf = (items: AuditProposal[]): string[] => items.map((i) => `a${i.id}`)

export function AuditTab({ slug, reloadKey, onChanged }: TabProps): JSX.Element {
  const url = useReferenceUrl()
  const filter: AuditFilter = isFilter(url.filter) ? url.filter : 'all'
  const [query, setQuery] = useState('')
  const { sources, failed, retry, rereading, leavingId, arrivedIds } = useTabData({
    slug, reloadKey, item: url.item, load, idsOf, onChanged,
  })

  const rows = useMemo(() => (sources ? buildAuditRows(sources) : null), [sources])
  const shown = useMemo(() => (rows ? filterAuditRows(rows, filter, query) : null), [rows, filter, query])
  // A stale ?item= reads as no item; the URL is left alone.
  const linkedRow = rows ? findAuditRow(rows, url.item) : null
  const fallbackId = shown?.waiting[0]?.id ?? shown?.accepted[0]?.id ?? shown?.declined[0]?.id ?? shown?.rejected[0]?.id ?? null
  const shownRow = useHeldRow(linkedRow, rows ? findAuditRow(rows, fallbackId) : null, rereading)
  useAssistantFocus({ proposal_id: shownRow?.item.id })

  const loadError = failed && (
    <div role="alert" className="flex items-center gap-3 text-body text-crimson">
      Could not load the audit.
      <button type="button" onClick={retry} className="rounded-control border border-rule px-2.5 py-1 text-meta text-ink">Retry</button>
    </div>
  )
  if (!shown || !rows) return loadError || <p className="text-body text-muted">Loading…</p>

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      <div className="grid min-h-0 flex-1 grid-cols-[288px_minmax(0,1fr)] gap-4 xl:grid-cols-[360px_minmax(0,1fr)] max-[720px]:grid-cols-1">
        <div className={`flex min-h-0 flex-col ${url.item ? 'max-[720px]:hidden' : ''}`}>
          <AuditList
            rows={shown}
            totals={rows}
            selectedId={shownRow?.id ?? null}
            leavingId={leavingId}
            arrivedIds={arrivedIds}
            query={query}
            onQuery={setQuery}
            filter={filter}
            onFilter={(f) => url.setFilter(f)}
            onSelect={(id, opts) => url.setItem(id, opts)}
          />
        </div>
        <section aria-label="Audit detail" className={`min-w-0 rounded-card border border-rule bg-surface p-5 ${url.item ? '' : 'max-[720px]:hidden'}`}>
          <button type="button" aria-label="Back to list" onClick={() => url.setItem(null)} className="mb-2 hidden items-center gap-1 text-meta text-indigo max-[720px]:inline-flex">
            <ChevronLeft size={14} aria-hidden="true" />List
          </button>
          {shownRow && (
            <dl>
              <Pair label="Japanese"><span lang="ja">{shownRow.item.key}</span></Pair>
            </dl>
          )}
        </section>
      </div>
    </div>
  )
}
