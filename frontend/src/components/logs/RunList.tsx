import { useEffect, useRef, type JSX } from 'react'
import type { RunListItem } from '../../types'
import { Card } from '../common/Card'
import { FilterChips } from '../common/FilterChips'
import { Pill } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'
import { filterRuns, KIND_LABELS, kindChips, runChips, type KindFilter, type RunFilter } from './filters'
import { elapsedOf, formatStarted, runPill, runSummary, runTitle, startedOf } from './format'

interface RowProps {
  run: RunListItem
  selected: boolean
  onSelect: (id: number) => void
}

function Row({ run, selected, onSelect }: RowProps): JSX.Element {
  const buttonRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (selected) {
      buttonRef.current?.scrollIntoView?.({ block: 'nearest' })
    }
  }, [selected])

  const pill = runPill(run)
  const pipeline = run.kind === 'pipeline'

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
        onClick={() => onSelect(run.id)}
        className="flex w-full flex-col gap-1 px-4 py-3 text-left hover:bg-paper"
      >
        <div className="flex w-full items-center gap-1.5">
          <Pill tone={pill.tone}>{pill.label}</Pill>
          <span className="ml-auto text-meta text-muted">
            {formatStarted(startedOf(run))}
          </span>
        </div>
        <span className="truncate text-body">{pipeline ? runTitle(run) : KIND_LABELS[run.kind]}</span>
        <span className="truncate text-meta text-muted">{pipeline ? runSummary(run) : elapsedOf(run) ?? ''}</span>
      </button>
    </li>
  )
}

export interface RunListProps {
  runs: RunListItem[]
  filter: RunFilter
  onFilter: (filter: RunFilter) => void
  kind?: KindFilter
  onKind?: (kind: KindFilter) => void
  selectedId: number | null
  onSelect: (id: number) => void
  note?: string
}

export function RunList({
  runs,
  filter,
  onFilter,
  kind = 'all',
  onKind,
  selectedId,
  onSelect,
  note,
}: RunListProps): JSX.Element {
  const visible = filterRuns(runs, filter, kind)

  return (
    <Card className="flex min-h-0 flex-col overflow-hidden">
      <div className="border-b border-rule p-3">
        <FilterChips
          label="Filter by status"
          chips={runChips(runs)}
          active={filter}
          onChange={(key) => onFilter(key as RunFilter)}
        />
        {onKind && (
          <select
            aria-label="Filter by kind"
            className="mt-2 w-full rounded-control border border-field bg-surface px-2.5 py-2 text-body text-ink"
            value={kind}
            onChange={(event) => onKind(event.target.value as KindFilter)}
          >
            {kindChips(runs).map((chip) => (
              <option key={chip.key} value={chip.key}>
                {`${chip.key === 'all' ? 'All kinds' : chip.label} (${chip.count})`}
              </option>
            ))}
          </select>
        )}
        {note && <p className="mt-2 text-meta text-muted">{note}</p>}
      </div>

      <ScrollRegion label="Run list" className="flex-1">
        {visible.length === 0 ? (
          <p className="p-4 text-meta text-muted">No runs with this status.</p>
        ) : (
          <ul>
            {visible.map((run) => (
              <Row
                key={run.id}
                run={run}
                selected={run.id === selectedId}
                onSelect={onSelect}
              />
            ))}
          </ul>
        )}
      </ScrollRegion>

      <div className="border-t border-rule px-4 py-2.5 text-meta text-muted">
        {`${visible.length} ${visible.length === 1 ? 'run' : 'runs'}`}
      </div>
    </Card>
  )
}
