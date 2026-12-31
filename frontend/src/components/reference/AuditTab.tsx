import { ChevronLeft } from 'lucide-react'
import { useMemo, useState, type JSX } from 'react'
import { NoticeBox } from '../common/NoticeBox'
import { WaitBars } from '../common/WaitBars'
import { secondaryButton } from '../common/buttons'
import { acceptProposal, getAudit, rejectProposal, restoreProposal, rollbackProposal } from '../../services/api'
import type { AuditProposal, ProposalEdit } from '../../types'
import { useAssistantFocus } from '../assistant/assistantContext'
import { buildAuditRows, filterAuditRows, findAuditRow, type AuditFilter, type AuditRow } from './auditRows'
import { AuditDetail } from './AuditDetail'
import { AuditList } from './AuditList'
import { useReferenceUrl, type TabProps } from './referenceUrl'
import { useHeldRow, useTabData, useTypedRow } from './useTabData'

const FILTERS: AuditFilter[] = ['all', 'waiting', 'accepted', 'declined', 'rejected']
const isFilter = (value: string | null): value is AuditFilter => FILTERS.some((f) => f === value)

const load = (slug: string): Promise<AuditProposal[]> => getAudit(slug).then((a) => a.items)
const idsOf = (items: AuditProposal[]): string[] => items.map((i) => `a${i.id}`)

export function AuditTab({ slug, reloadKey, onChanged, onDirtyChange }: TabProps): JSX.Element {
  const url = useReferenceUrl()
  const filter: AuditFilter = isFilter(url.filter) ? url.filter : 'all'
  const [query, setQuery] = useState('')
  const { typedId, setTypedId } = useTypedRow(url.item) // ticked renderings
  const { sources, isLoading, failed, retry, busy, rereading, leavingId, arrivedIds, markArrived, act, leave } = useTabData({
    slug, reloadKey, item: url.item, load, idsOf, onChanged,
  })

  const rows = useMemo(() => (sources ? buildAuditRows(sources) : null), [sources])
  const shown = useMemo(() => (rows ? filterAuditRows(rows, filter, query) : null), [rows, filter, query])
  // A stale ?item= reads as no item; the URL is left alone.
  const linkedRow = rows ? findAuditRow(rows, url.item) ?? findAuditRow(rows, typedId) : null
  const fallbackId = shown?.waiting[0]?.id ?? shown?.accepted[0]?.id ?? shown?.declined[0]?.id ?? shown?.rejected[0]?.id ?? null
  const shownRow = useHeldRow(linkedRow, rows ? findAuditRow(rows, fallbackId) : null, rereading || typedId !== null)
  const shownId = shownRow?.id ?? null
  const reportTyped = (dirty: boolean) => {
    setTypedId(dirty ? shownId : null)
    onDirtyChange(dirty)
  }
  useAssistantFocus({ proposal_id: shownRow?.item.id })

  /** The waiting row to open once `row` leaves Waiting: the next one, else the one before, else none. */
  function nextAfter(row: AuditRow): string | null {
    const list = shown?.waiting ?? []
    const rest = list.filter((r) => r.id !== row.id)
    const at = list.findIndex((r) => r.id === row.id)
    return (rest[at] ?? rest[at - 1])?.id ?? null
  }
  const acceptRow = (row: AuditRow, edit: ProposalEdit) => {
    const next = nextAfter(row)
    return act('Accepted.', () => leave(row.id, () => acceptProposal(slug, row.item.id, edit)), () => {
      markArrived([row.id])
      reportTyped(false) // before setItem: the page's guard reads this at once
      url.setItem(next)
    })
  }
  const rejectRow = (row: AuditRow) => {
    const next = nextAfter(row)
    return act('Rejected.', () => leave(row.id, () => rejectProposal(slug, row.item.id)), () => {
      reportTyped(false)
      url.setItem(next)
    })
  }
  const rollBackRow = (row: AuditRow) => act('Rolled back.', () => rollbackProposal(slug, row.item.id), () => markArrived([row.id]))
  const restoreRow = (row: AuditRow) => act('Restored.', () => restoreProposal(slug, row.item.id), () => markArrived([row.id]))

  const loadError = failed && (
    <NoticeBox tone="error" action={<button type="button" onClick={retry} className={secondaryButton}>Retry</button>}>
      Could not load the audit.
    </NoticeBox>
  )

  return (
    <div aria-busy={isLoading} className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      <div className="grid min-h-0 flex-1 grid-cols-[288px_minmax(0,1fr)] gap-4 xl:grid-cols-[360px_minmax(0,1fr)] max-[720px]:grid-cols-1">
        <div className={`flex min-h-0 flex-col ${url.item ? 'max-[720px]:hidden' : ''}`}>
          <AuditList
            rows={shown}
            totals={rows}
            isLoading={isLoading}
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
        <section aria-label="Audit detail" className={`min-h-0 min-w-0 overflow-y-auto rounded-card border border-rule bg-surface p-5 ${url.item ? '' : 'max-[720px]:hidden'}`}>
          <button type="button" aria-label="Back to list" onClick={() => url.setItem(null)} className="mb-2 hidden items-center gap-1 text-meta text-indigo max-[720px]:inline-flex">
            <ChevronLeft size={14} aria-hidden="true" />List
          </button>
          {isLoading && <WaitBars rows={5} />}
          {shownRow && (
            <AuditDetail
              key={shownRow.item.id}
              slug={slug}
              item={shownRow.item}
              busy={busy}
              onAccept={(edit) => acceptRow(shownRow, edit)}
              onReject={() => rejectRow(shownRow)}
              onRollback={() => rollBackRow(shownRow)}
              onRestore={() => restoreRow(shownRow)}
              onDirtyChange={reportTyped}
            />
          )}
        </section>
      </div>
    </div>
  )
}
