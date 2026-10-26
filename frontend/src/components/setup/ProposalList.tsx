import { useEffect, useRef, type JSX } from 'react'
import type { Proposal } from '../../types'
import { Card } from '../common/Card'
import { FilterChips, type Chip } from '../common/FilterChips'
import { Pill, type PillTone } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'

export interface ProposalListProps {
  items: Proposal[]
  selectedId: number | null
  onSelect: (id: number) => void
  chips: Chip[]
  filter: string
  onFilter: (key: string) => void
}

function proposalListPill(item: Proposal): { label: string; tone: PillTone } {
  if (item.status === 'accepted') {
    return { label: 'Accepted', tone: 'moss' }
  }
  if (item.status === 'rejected') {
    return { label: 'Rejected', tone: 'neutral' }
  }
  if (item.payload.marker === 'drift') {
    return { label: 'Drift', tone: 'ochre' }
  }
  if (item.payload.marker === 'stiff') {
    return { label: 'Stiff', tone: 'ochre' }
  }
  return { label: item.payload.category, tone: 'neutral' }
}

function ProposalRow({
  item,
  selected,
  onSelect,
}: {
  item: Proposal
  selected: boolean
  onSelect: (id: number) => void
}) {
  const buttonRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (selected) {
      buttonRef.current?.scrollIntoView?.({ block: 'nearest' })
    }
  }, [selected])

  const pill = proposalListPill(item)

  return (
    <li
      className={`border-b border-rule border-l-[3px] ${
        selected ? 'border-l-indigo-solid bg-indigo-tint' : 'border-l-transparent'
      }`}
    >
      <button
        ref={buttonRef}
        type="button"
        aria-current={selected ? 'true' : undefined}
        onClick={() => onSelect(item.id)}
        className="flex w-full flex-col gap-1 px-4 py-3 text-left hover:bg-paper"
      >
        <div className="flex w-full items-center justify-between gap-1.5">
          <span lang="ja" className="truncate text-body font-medium text-ink">
            {item.key}
          </span>
          <Pill tone={pill.tone}>{pill.label}</Pill>
        </div>
        <span className="truncate text-meta text-muted">
          {item.payload.english}
        </span>
      </button>
    </li>
  )
}

export function ProposalList({
  items,
  selectedId,
  onSelect,
  chips,
  filter,
  onFilter,
}: ProposalListProps): JSX.Element {
  return (
    <Card as="section" className="flex min-h-0 flex-col overflow-hidden">
      <div className="border-b border-rule p-3">
        <FilterChips
          chips={chips}
          active={filter}
          onChange={onFilter}
          label="Filter by status"
        />
      </div>
      <ScrollRegion label="Queue" className="flex-1 divide-y divide-rule">
        {items.length === 0 ? (
          <p className="p-4 text-meta text-muted">No proposals</p>
        ) : (
          <ul className="m-0 list-none divide-y divide-rule p-0">
            {items.map((item) => (
              <ProposalRow
                key={item.id}
                item={item}
                selected={item.id === selectedId}
                onSelect={onSelect}
              />
            ))}
          </ul>
        )}
      </ScrollRegion>
    </Card>
  )
}
