import { useEffect, useRef, type JSX, type ReactNode } from 'react'
import { FilterChips, type Chip } from '../common/FilterChips'
import { ScrollRegion } from '../common/ScrollRegion'
import { dialogOpen } from '../common/dialogOpen'
import { isTyping } from '../common/isTyping'
import { WaitBars } from '../common/WaitBars'
import { JaName } from './JaName'

/** How long a row takes to leave Waiting; the `.ref-leaving` animation in tokens.css runs the same time. */
export const MOVE_MS = 260

export interface RefListRow { id: string; title: string; subline: string; right: ReactNode }
export interface RefListGroup { key: string; label: string; count: number; waiting?: boolean; rows: RefListRow[] }
export interface RefListProps {
  /** `<section aria-label>`. */
  label: string
  /** The scroll region's label; defaults to `<label> rows`. */
  rowsLabel?: string
  /** The search input's aria-label. */
  searchLabel: string
  placeholder: string
  query: string
  onQuery: (q: string) => void
  chips: Chip[]
  filter: string
  onFilter: (f: string) => void
  chipsLabel: string
  /** A group with no rows is left out. Null before the first read lands. */
  groups: RefListGroup[] | null
  /** The first read is out: bars stand in for the rows. */
  isLoading?: boolean
  selectedId: string | null
  /** A row leaving Waiting. */
  leavingId: string | null
  /** Rows that just landed (accept) or just arrived (a poll). */
  arrivedIds: ReadonlySet<string>
  /** `j` and `k` pass `{ replace: true }`; a click pushes. */
  onSelect: (id: string, opts?: { replace?: boolean }) => void
  /** The header button (Add term, Add character). */
  action?: ReactNode
  footer: ReactNode
  /** Shown when every group is empty. */
  emptyText: string
}

function Row({ row, selected, leaving, arrived, onSelect }: {
  row: RefListRow
  selected: boolean
  leaving: boolean
  arrived: boolean
  onSelect: () => void
}): JSX.Element {
  const ref = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (selected) ref.current?.scrollIntoView?.({ block: 'nearest' })
  }, [selected])
  return (
    <li>
      <button
        ref={ref}
        type="button"
        data-layout-multiline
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
          <span className="min-w-0 font-medium text-ink"><JaName text={row.title} /></span>
          {row.right}
        </span>
        <span className="mt-0.5 block text-meta text-muted [overflow-wrap:anywhere]">{row.subline}</span>
      </button>
    </li>
  )
}

export function RefList({
  label, rowsLabel, searchLabel, placeholder, query, onQuery, chips, filter, onFilter, chipsLabel, groups, isLoading,
  selectedId, leavingId, arrivedIds, onSelect, action, footer, emptyText,
}: RefListProps): JSX.Element {
  const search = useRef<HTMLInputElement>(null)
  const shown = (groups ?? []).filter((g) => g.rows.length > 0)
  const order = shown.flatMap((g) => g.rows)

  // The latest props, so the window listener is set up once.
  const latest = useRef({ order, selectedId, onSelect })
  useEffect(() => {
    latest.current = { order, selectedId, onSelect }
  })
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return
      // Behind a modal dialog, or the list is hidden (a phone showing the detail): the keys are not ours.
      if (dialogOpen() || search.current?.checkVisibility?.() === false) return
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

  return (
    // Before its rows it takes the height a full list gets, so the footer does not jump.
    <section aria-label={label} className={`flex min-h-0 min-w-0 flex-col overflow-hidden rounded-card border border-rule bg-surface ${groups ? '' : 'flex-1'}`}>
      <header className="flex flex-col gap-3 border-b border-rule p-4">
        <div className="flex items-center gap-2">
          <input
            ref={search}
            type="search"
            aria-label={searchLabel}
            placeholder={placeholder}
            value={query}
            onChange={(e) => onQuery(e.target.value)}
            className="min-w-0 flex-1 rounded-control border border-field px-3 py-1.5 text-body"
          />
          {action}
        </div>
        <FilterChips label={chipsLabel} chips={chips} active={filter} onChange={onFilter} />
      </header>
      <ScrollRegion label={rowsLabel ?? `${label} rows`} className="flex-1 pb-2">
        {shown.map((g) => (
          <section key={g.key}>
            <h3 className={`px-4 pb-1 pt-3 text-meta font-semibold ${g.waiting ? 'text-ochre-ink' : 'text-muted'}`}>{`${g.label} ${g.count}`}</h3>
            <ul>
              {g.rows.map((row) => (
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
        ))}
        {isLoading && <WaitBars rows={6} className="px-4 py-4" />}
        {groups && order.length === 0 && <p className="px-4 py-3 text-body text-muted">{emptyText}</p>}
      </ScrollRegion>
      <footer className="flex items-center gap-4 border-t border-rule px-4 py-2.5 text-meta text-muted">{footer}</footer>
    </section>
  )
}
