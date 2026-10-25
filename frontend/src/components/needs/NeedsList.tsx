import { useEffect, useRef } from 'react'
import type { LineOut } from '../../types'
import { MaskedText } from '../common/MaskedText'

function chipColor(reason: string): string {
  if (reason === 'Flag') return 'text-ochre-ink'
  if (reason === 'Orphaned') return 'text-muted'
  return 'text-crimson'
}

function Row({ line, selected, onSelect }: { line: LineOut; selected: boolean; onSelect: (id: number) => void }) {
  const button = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (selected) button.current?.scrollIntoView?.({ block: 'nearest' }) // jsdom has no scrollIntoView
  }, [selected])
  const reason = line.reasons[0]
  // An orphan's ordinal is parked at a negative number, so it has no line number to show.
  const where = line.status === 'orphaned' ? line.file_path : `${line.file_path}, line ${line.ordinal}`
  return (
    <li className={`border-b border-rule border-l-[3px] ${selected ? 'border-l-indigo bg-indigo-tint' : 'border-l-transparent'}`}>
      <button
        ref={button}
        type="button"
        aria-current={selected ? 'true' : undefined}
        onClick={() => onSelect(line.id)}
        className="flex w-full flex-col gap-1 px-4 py-3 text-left hover:bg-paper"
      >
        <span className="truncate text-meta text-muted">{where}</span>
        <span lang="ja" className="truncate text-jp">
          <MaskedText text={line.source} />
        </span>
        {reason && (
          <span className={`flex items-center gap-1.5 text-meta font-medium ${chipColor(reason)}`}>
            <span aria-hidden="true" className="size-1.5 shrink-0 bg-current" />
            <span>{reason}</span>
          </span>
        )}
      </button>
    </li>
  )
}

interface NeedsListProps {
  items: LineOut[]
  total: number
  selectedId: number | null
  onSelect: (id: number) => void
}

/** The queue: lines the agents could not settle, each with the first reason it is here. */
export function NeedsList({ items, total, selectedId, onSelect }: NeedsListProps) {
  return (
    <div className="flex w-[360px] shrink-0 flex-col border-r border-rule bg-surface">
      <div className="border-b border-rule px-4 py-4">
        <h2 className="text-page font-semibold">Needs you</h2>
        <p className="text-body text-muted">
          {total} {total === 1 ? 'line' : 'lines'} the agents left for you
        </p>
      </div>
      <ul className="min-h-0 flex-1 overflow-auto">
        {items.map((line) => (
          <Row key={line.id} line={line} selected={line.id === selectedId} onSelect={onSelect} />
        ))}
      </ul>
    </div>
  )
}
