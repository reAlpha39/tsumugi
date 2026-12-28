import { useEffect, useRef, type JSX, type Ref } from 'react'
import type { FileOut } from '../../types'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import { countText, NOT_IN_A_ROUTE, routeLabel } from './routeText'
import { unrouted, type DraftRoute } from './routesDraft'

export interface RouteListProps {
  draft: DraftRoute[]
  files: FileOut[]
  /** The key of a route; null is "Not in a route". */
  selected: number | null
  onSelect: (key: number | null) => void
  /** The button of the selected row. */
  selectedRef?: Ref<HTMLButtonElement>
}

function Row({ label, scripts, selected, onSelect, buttonRef }: {
  label: string
  scripts: FileOut[]
  selected: boolean
  onSelect: () => void
  buttonRef?: Ref<HTMLButtonElement>
}): JSX.Element {
  const row = useRef<HTMLLIElement>(null)
  useEffect(() => {
    if (selected) row.current?.scrollIntoView?.({ block: 'nearest' })
  }, [selected])
  const counts = countText(scripts)
  return (
    <li ref={row} className={`border-b border-rule border-l-[3px] ${selected ? 'border-l-indigo-solid bg-indigo-tint' : 'border-l-transparent'}`}>
      <button
        ref={buttonRef}
        type="button"
        data-layout-multiline
        aria-current={selected ? 'true' : undefined}
        onClick={onSelect}
        className="flex w-full flex-col gap-1 px-4 py-2.5 text-left hover:bg-paper"
      >
        <span className="max-w-full truncate text-body font-medium" title={label}>{label}</span>
        {counts && <span className="text-meta text-muted">{counts}</span>}
      </button>
    </li>
  )
}

/** The routes in the order of the story, then the scripts in none of them. */
export function RouteList({ draft, files, selected, onSelect, selectedRef }: RouteListProps): JSX.Element {
  const byId = new Map(files.map((file) => [file.id, file]))
  return (
    <Card className="flex min-h-0 min-w-0 flex-col overflow-hidden max-[720px]:shrink-0">
      <ScrollRegion label="Route list" className="flex-1">
        <ul>
          {draft.map((route) => (
            <Row
              key={route.key}
              label={routeLabel(route)}
              scripts={route.scripts.flatMap((id) => byId.get(id) ?? [])}
              selected={route.key === selected}
              onSelect={() => onSelect(route.key)}
              buttonRef={route.key === selected ? selectedRef : undefined}
            />
          ))}
          <Row
            label={NOT_IN_A_ROUTE}
            scripts={unrouted(draft, files)}
            selected={selected === null}
            onSelect={() => onSelect(null)}
            buttonRef={selected === null ? selectedRef : undefined}
          />
        </ul>
      </ScrollRegion>
    </Card>
  )
}
