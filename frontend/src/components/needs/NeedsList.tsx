import { useEffect, useRef, type ReactNode } from 'react'
import type { LineOut } from '../../types'
import { Card } from '../common/Card'
import { FilterChips, type Chip } from '../common/FilterChips'
import { MaskedText } from '../common/MaskedText'
import { Pill, type PillTone } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'
import { reasonTone } from './reasons'

const defaultBadge = (line: LineOut): { label: string; tone: PillTone } | null => {
  const reason = line.reasons[0]
  return reason ? { label: reason, tone: reasonTone(reason) } : null
}

function Row({
  line,
  selected,
  onSelect,
  badge,
}: {
  line: LineOut
  selected: boolean
  onSelect: (id: number) => void
  badge: (line: LineOut) => { label: string; tone: PillTone } | null
}) {
  const button = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (selected) button.current?.scrollIntoView?.({ block: 'nearest' }) // jsdom has no scrollIntoView
  }, [selected])
  const pill = badge(line)
  // An orphan's ordinal is parked at a negative number, so it has no line number to show.
  const where = line.status === 'orphaned' ? line.file_path : `${line.file_path}, line ${line.ordinal}`
  return (
    <li
      className={`border-b border-rule border-l-[3px] ${
        selected ? 'border-l-indigo-solid bg-indigo-tint' : 'border-l-transparent'
      }`}
    >
      <button
        ref={button}
        type="button"
        aria-current={selected ? 'true' : undefined}
        onClick={() => onSelect(line.id)}
        className="flex w-full flex-col gap-1 px-4 py-3 text-left hover:bg-paper"
      >
        <div className="flex w-full items-center gap-1.5">
          {pill && <Pill tone={pill.tone}>{pill.label}</Pill>}
          <span className="ml-auto truncate text-meta text-muted">{where}</span>
        </div>
        <span lang="ja" className="truncate text-body">
          <MaskedText text={line.source} />
        </span>
        <span className="truncate text-meta text-muted">
          {line.translation ? <MaskedText text={line.translation} /> : 'Not translated yet'}
        </span>
      </button>
    </li>
  )
}

export interface NeedsListProps {
  items: LineOut[]
  total: number
  selectedId: number | null
  onSelect: (id: number) => void
  chips: Chip[]
  filter: string
  onFilter: (key: string) => void
  chipsNote?: string
  /** A second, narrower filter under the chips. */
  subFilter?: ReactNode
  badge?: (line: LineOut) => { label: string; tone: PillTone } | null
  footer?: ReactNode
  filterLabel?: string
  /** Shown in place of the rows when there are none. */
  emptyText?: string
}

/** The queue: lines the agents could not settle, each with the first reason it is here. */
export function NeedsList({
  items,
  total,
  selectedId,
  onSelect,
  chips,
  filter,
  onFilter,
  chipsNote,
  subFilter,
  badge = defaultBadge,
  footer,
  filterLabel = 'Filter by reason',
  emptyText,
}: NeedsListProps) {
  return (
    <Card className="flex min-h-0 flex-col overflow-hidden">
      <div className="border-b border-rule p-3">
        <FilterChips label={filterLabel} chips={chips} active={filter} onChange={onFilter} />
        {subFilter}
        {chipsNote && <p className="mt-2 text-meta text-muted">{chipsNote}</p>}
      </div>
      <ScrollRegion label="Queue" className="flex-1">
        {items.length === 0 && emptyText && <p className="px-4 py-3 text-body text-muted">{emptyText}</p>}
        <ul>
          {items.map((line) => (
            <Row
              key={line.id}
              line={line}
              selected={line.id === selectedId}
              onSelect={onSelect}
              badge={badge}
            />
          ))}
        </ul>
      </ScrollRegion>
      {footer !== undefined ? (
        footer
      ) : (
        <div className="flex justify-between border-t border-rule px-4 py-2.5 text-meta text-muted">
          <span>{total} waiting</span>
          <span className="max-[720px]:hidden">J / K next, previous</span>
        </div>
      )}
    </Card>
  )
}
