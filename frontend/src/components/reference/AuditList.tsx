import type { JSX } from 'react'
import type { Chip } from '../common/FilterChips'
import { auditPill, auditSubline, type AuditFilter, type AuditRow, type AuditRows } from './auditRows'
import { RefList, type RefListProps, type RefListRow } from './RefList'
import { RefPill } from './RefPill'

export interface AuditListProps extends Pick<RefListProps, 'selectedId' | 'leavingId' | 'arrivedIds' | 'query' | 'onQuery' | 'onSelect' | 'isLoading'> {
  /** The rows to show, after the filter and the search. Null before the first read lands. */
  rows: AuditRows | null
  /** Every row, before the filter and the search: the chip counts. */
  totals: AuditRows | null
  filter: AuditFilter
  onFilter: (f: AuditFilter) => void
}

const KEY = 'rounded-control border border-rule px-1.5 font-sans text-meta'

const toRow = ({ id, item }: AuditRow): RefListRow => {
  const pill = auditPill(item)
  return { id, title: item.key, subline: auditSubline(item), right: pill && <RefPill label={pill.label} tone={pill.tone} /> }
}

export function AuditList({ rows, totals, filter, onFilter, ...list }: AuditListProps): JSX.Element {
  const all = totals && totals.waiting.length + totals.accepted.length + totals.declined.length + totals.rejected.length
  const chips: Chip[] = [
    { key: 'all', label: 'All', count: all ?? undefined },
    { key: 'waiting', label: 'Waiting', count: totals?.waiting.length, tone: 'ochre' },
    { key: 'accepted', label: 'Accepted', count: totals?.accepted.length },
    { key: 'declined', label: 'Declined', count: totals?.declined.length },
    { key: 'rejected', label: 'Rejected', count: totals?.rejected.length },
  ]
  return (
    <RefList
      {...list}
      label="Audit list"
      rowsLabel="Audit rows"
      searchLabel="Search Japanese or English"
      placeholder="Search Japanese or English"
      chips={chips}
      filter={filter}
      onFilter={(key) => onFilter(key as AuditFilter)}
      chipsLabel="Audit filter"
      groups={rows && [
        { key: 'waiting', label: 'Waiting for you', count: rows.waiting.length, waiting: true, rows: rows.waiting.map(toRow) },
        { key: 'accepted', label: 'Accepted', count: rows.accepted.length, rows: rows.accepted.map(toRow) },
        { key: 'declined', label: 'Declined', count: rows.declined.length, rows: rows.declined.map(toRow) },
        { key: 'rejected', label: 'Rejected', count: rows.rejected.length, rows: rows.rejected.map(toRow) },
      ]}
      footer={
        <>
          <span><kbd className={KEY}>j</kbd> <kbd className={KEY}>k</kbd> move</span>
          <span><kbd className={KEY}>/</kbd> search</span>
        </>
      }
      emptyText="No audit yet"
    />
  )
}
