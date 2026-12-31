import type { JSX } from 'react'
import { secondaryButton } from '../common/buttons'
import type { Chip } from '../common/FilterChips'
import { rowPill, rowSubline, type GlossaryFilter, type GlossaryRow, type GlossaryRows } from './glossaryRows'
import { RefList, type RefListRow } from './RefList'
import { RefPill } from './RefPill'

export { MOVE_MS } from './RefList'

export interface GlossaryListProps {
  /** Null before the first read lands. */
  rows: GlossaryRows | null
  isLoading?: boolean
  /** "In the glossary N" counts the filtered live rows. */
  liveTotal: number
  selectedId: string | null
  /** A row leaving Waiting. */
  leavingId: string | null
  /** Rows that just landed (accept) or just arrived (a poll). */
  arrivedIds: ReadonlySet<string>
  query: string
  onQuery: (q: string) => void
  filter: GlossaryFilter
  onFilter: (f: GlossaryFilter) => void
  /** `j` and `k` pass `{ replace: true }`; a click pushes. */
  onSelect: (id: string, opts?: { replace?: boolean }) => void
  onAddTerm: () => void
  /** An edit or a new term is open: Add term would replace its draft. */
  addDisabled?: boolean
}

const CHIPS: Chip[] = [
  { key: 'all', label: 'All' },
  { key: 'waiting', label: 'Waiting' },
  { key: 'flexible', label: 'Flexible' },
  { key: 'edited', label: 'Edited since accepted' },
  { key: 'rejected', label: 'Rejected' },
]

const KEY = 'rounded-control border border-rule px-1.5 font-sans text-meta'

const toRow = (row: GlossaryRow): RefListRow => {
  const pill = rowPill(row)
  return {
    id: row.id,
    title: row.japanese,
    subline: rowSubline(row),
    right: pill && <RefPill label={pill.label} tone={pill.tone} />,
  }
}

export function GlossaryList({
  rows, isLoading, liveTotal, selectedId, leavingId, arrivedIds, query, onQuery, filter, onFilter, onSelect, onAddTerm, addDisabled,
}: GlossaryListProps): JSX.Element {
  return (
    <RefList
      label="Glossary list"
      rowsLabel="Glossary terms"
      searchLabel="Search glossary"
      placeholder="Search Japanese or English"
      query={query}
      onQuery={onQuery}
      chips={CHIPS}
      filter={filter}
      onFilter={(key) => onFilter(key as GlossaryFilter)}
      chipsLabel="Glossary filter"
      isLoading={isLoading}
      groups={rows && [
        { key: 'waiting', label: 'Waiting for you', count: rows.waiting.length, waiting: true, rows: rows.waiting.map(toRow) },
        { key: 'live', label: 'In the glossary', count: liveTotal, rows: rows.live.map(toRow) },
        { key: 'rejected', label: 'Rejected', count: rows.rejected.length, rows: rows.rejected.map(toRow) },
      ]}
      selectedId={selectedId}
      leavingId={leavingId}
      arrivedIds={arrivedIds}
      onSelect={onSelect}
      action={
        <button type="button" onClick={onAddTerm} disabled={addDisabled} className={`${secondaryButton} shrink-0`}>
          Add term
        </button>
      }
      footer={
        <>
          <span><kbd className={KEY}>j</kbd> <kbd className={KEY}>k</kbd> move</span>
          <span><kbd className={KEY}>/</kbd> search</span>
        </>
      }
      emptyText="No terms match."
    />
  )
}
