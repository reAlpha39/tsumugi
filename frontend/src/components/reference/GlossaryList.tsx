import { useEffect, useRef, type JSX } from 'react'
import { FilterChips, type Chip } from '../common/FilterChips'
import { ScrollRegion } from '../common/ScrollRegion'
import { isTyping } from '../common/isTyping'
import { JaName } from './JaName'
import { rowPill, rowSubline, type GlossaryFilter, type GlossaryRow, type GlossaryRows } from './glossaryRows'

/** How long a row takes to leave Waiting; the `.ref-leaving` animation in tokens.css runs the same time. */
export const MOVE_MS = 260

export interface GlossaryListProps {
  rows: GlossaryRows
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

const PILL_TONE = {
  ochre: 'bg-ochre-tint text-ochre-ink',
  crimson: 'bg-crimson-tint text-crimson',
  indigo: 'bg-indigo-tint text-indigo',
  neutral: 'bg-paper text-muted',
} as const

const KEY = 'rounded-control border border-rule px-1.5 font-sans text-meta'

function Row({ row, selected, leaving, arrived, onSelect }: {
  row: GlossaryRow
  selected: boolean
  leaving: boolean
  arrived: boolean
  onSelect: () => void
}): JSX.Element {
  const ref = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (selected) ref.current?.scrollIntoView?.({ block: 'nearest' })
  }, [selected])
  const pill = rowPill(row)
  return (
    <li>
      <button
        ref={ref}
        type="button"
        aria-current={selected || undefined}
        onClick={onSelect}
        className={[
          'block w-full min-w-0 border-l-2 px-4 py-2.5 text-left',
          selected ? 'border-indigo-solid bg-indigo-tint' : 'border-transparent hover:bg-paper',
          leaving ? 'ref-leaving' : '',
          arrived ? 'ref-arrived' : '',
        ].join(' ')}
      >
        <span className="flex items-start justify-between gap-2">
          <span className="min-w-0 font-medium text-ink"><JaName text={row.japanese} /></span>
          {pill && (
            <span className={`shrink-0 whitespace-nowrap rounded-full px-2 text-meta font-medium ${PILL_TONE[pill.tone]}`}>{pill.label}</span>
          )}
        </span>
        <span className="mt-0.5 block text-meta text-muted [overflow-wrap:anywhere]">{rowSubline(row)}</span>
      </button>
    </li>
  )
}

export function GlossaryList({
  rows, liveTotal, selectedId, leavingId, arrivedIds, query, onQuery, filter, onFilter, onSelect, onAddTerm, addDisabled,
}: GlossaryListProps): JSX.Element {
  const search = useRef<HTMLInputElement>(null)
  const order = [...rows.waiting, ...rows.live, ...rows.rejected]

  // The latest props, so the window listener is set up once.
  const latest = useRef({ order, selectedId, onSelect })
  useEffect(() => {
    latest.current = { order, selectedId, onSelect }
  })
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return
      // Behind a dialog, or the list is hidden (a phone showing the detail): the keys are not ours.
      if (document.querySelector('[role="alertdialog"], [role="dialog"]') || search.current?.checkVisibility?.() === false) return
      if (e.key === '/') {
        e.preventDefault()
        search.current?.focus()
        return
      }
      if (e.key !== 'j' && e.key !== 'k') return
      const { order: list, selectedId: current, onSelect: select } = latest.current
      const at = list.findIndex((r) => r.id === current)
      const next = list[e.key === 'j' ? at + 1 : Math.max(at - 1, 0)]
      if (next && next.id !== current) select(next.id, { replace: true })
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const group = (title: string, list: GlossaryRow[], tone = 'text-muted') =>
    list.length > 0 && (
      <section>
        <h3 className={`px-4 pb-1 pt-3 text-meta font-semibold ${tone}`}>{title}</h3>
        <ul>
          {list.map((row) => (
            <Row
              key={row.id}
              row={row}
              selected={row.id === selectedId}
              leaving={row.id === leavingId}
              arrived={arrivedIds.has(row.id)}
              onSelect={() => onSelect(row.id)}
            />
          ))}
        </ul>
      </section>
    )

  return (
    <section aria-label="Glossary list" className="flex min-h-0 min-w-0 flex-col overflow-hidden rounded-card border border-rule bg-surface">
      <header className="flex flex-col gap-3 border-b border-rule p-4">
        <div className="flex items-center gap-2">
          <input
            ref={search}
            type="search"
            aria-label="Search glossary"
            placeholder="Search Japanese or English"
            value={query}
            onChange={(e) => onQuery(e.target.value)}
            className="min-w-0 flex-1 rounded-control border border-rule px-3 py-1.5 text-body"
          />
          <button type="button" onClick={onAddTerm} disabled={addDisabled} className="shrink-0 rounded-control border border-rule px-2.5 py-1.5 text-meta font-medium text-ink hover:bg-paper disabled:opacity-50">
            Add term
          </button>
        </div>
        <FilterChips label="Glossary filter" chips={CHIPS} active={filter} onChange={(key) => onFilter(key as GlossaryFilter)} />
      </header>
      <ScrollRegion label="Glossary terms" className="flex-1 pb-2">
        {group(`Waiting for you ${rows.waiting.length}`, rows.waiting, 'text-ochre-ink')}
        {group(`In the glossary ${liveTotal}`, rows.live)}
        {group(`Rejected ${rows.rejected.length}`, rows.rejected)}
        {order.length === 0 && <p className="px-4 py-3 text-body text-muted">No terms match.</p>}
      </ScrollRegion>
      <footer className="flex items-center gap-4 border-t border-rule px-4 py-2.5 text-meta text-muted">
        <span><kbd className={KEY}>j</kbd> <kbd className={KEY}>k</kbd> move</span>
        <span><kbd className={KEY}>/</kbd> search</span>
      </footer>
    </section>
  )
}
