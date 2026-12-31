import { Plus } from 'lucide-react'
import { useEffect, useId, useMemo, useRef, type JSX, type ReactNode, type Ref } from 'react'
import type { FileOut } from '../../types'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import { WaitBars } from '../common/WaitBars'
import { CARD_HEIGHT, layOut, linePath, type Point } from './routeLayout'
import { countText, linesText, NOT_IN_A_ROUTE, routeLabel, scriptsText } from './routeText'
import { above, unrouted, type DraftRoute } from './routesDraft'

export interface RouteChartProps {
  draft: DraftRoute[]
  files: FileOut[]
  /** The key of a route; null is "Not in a route". */
  selected: number | null
  onSelect: (key: number | null) => void
  /** Adds a route that reads the given one first; null adds one that depends on nothing. */
  onAdd: (after: number | null) => void
  /** The button of the selected route, or of "Not in a route". */
  selectedRef?: Ref<HTMLButtonElement>
  /** The right side of the bar; never locked. */
  tools: ReactNode
  /** Nothing can be selected or added. */
  isLocked: boolean
  /** The width the chart may take, its padding not counted. */
  width: number
  /** One route a row, for a narrow screen. */
  isTree: boolean
  /** The routes are not read yet: bars stand in for the flowchart. */
  isLoading?: boolean
  className?: string
}

/** The selected one's border is a pixel wider, so its padding is a pixel less. */
const CARD_LOOK = {
  selected: 'border-2 border-indigo bg-indigo-tint',
  earlier: 'border border-indigo bg-paper',
  other: 'border border-rule bg-paper hover:border-indigo-line',
}

const at = ([left, top]: Point, width: number) => ({ left, top, width, height: CARD_HEIGHT })

function RouteCard({ route, lines, place, width, state, onSelect, onAddAfter, buttonRef }: {
  route: DraftRoute
  lines: number
  place: Point
  width: number
  /** `earlier`: the selected route is read after this one. */
  state: 'selected' | 'earlier' | null
  onSelect: () => void
  onAddAfter: () => void
  buttonRef?: Ref<HTMLButtonElement>
}): JSX.Element {
  const card = useRef<HTMLLIElement>(null)
  const isSelected = state === 'selected'
  useEffect(() => {
    if (isSelected) card.current?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
  }, [isSelected])
  const label = routeLabel(route)
  const look = `${CARD_LOOK[state ?? 'other']} ${isSelected ? 'px-[7px] py-1' : 'px-2 py-[5px]'}`
  return (
    <li ref={card} className={`absolute scroll-m-5 ${isSelected ? 'z-10' : ''}`} style={at(place, width)}>
      <button
        ref={buttonRef}
        type="button"
        data-layout-multiline
        aria-current={isSelected ? 'true' : undefined}
        title={label}
        onClick={onSelect}
        className={`flex size-full flex-col rounded-card text-left ${look}`}
      >
        <span className="w-full truncate text-body font-medium">{label}</span>
        <span className="w-full truncate text-meta text-muted">
          {linesText(lines) || scriptsText(route.scripts.length) || 'No scripts'}
        </span>
      </button>
      {isSelected && (
        <button
          type="button"
          aria-label={`Add a route after ${label}`}
          title={`Add a route after ${label}`}
          onClick={onAddAfter}
          className="absolute -right-3 -bottom-3 flex size-6 items-center justify-center rounded-full border border-indigo bg-surface text-indigo hover:bg-indigo-tint"
        >
          <Plus size={14} aria-hidden="true" />
        </button>
      )}
    </li>
  )
}

/** The scripts in no route, then the routes as a flowchart in story order. */
export function RouteChart({ draft, files, selected, onSelect, onAdd, selectedRef, tools, isLocked, width, isTree, isLoading, className = '' }: RouteChartProps): JSX.Element {
  const id = useId()
  const linesOf = useMemo(() => new Map(files.map((file) => [file.id, file.lines])), [files])
  const chart = useMemo(() => layOut(draft, width, isTree), [draft, width, isTree])
  const earlier = useMemo(() => (selected === null ? new Set<number>() : above(draft, selected)), [draft, selected])
  const isRead = (key: number) => key === selected || earlier.has(key)
  const lines = chart.lines.map((line) => ({ ...line, isOn: isRead(line.from) && isRead(line.to) }))
  const byKey = new Map(draft.map((route) => [route.key, route]))
  const rest = countText(unrouted(draft, files))
  const isRestSelected = selected === null && !isLoading
  return (
    <Card as="section" aria-label="Route list" className={`flex min-h-0 min-w-0 flex-col overflow-hidden ${className}`}>
      {/* Outside the scrolled part, so what is still to be sorted stays in view. */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-rule py-2.5 pr-3 pl-5 max-[720px]:px-4">
        <button
          ref={isRestSelected ? selectedRef : undefined}
          type="button"
          inert={isLocked}
          aria-current={isRestSelected ? 'true' : undefined}
          onClick={() => onSelect(null)}
          className={`flex min-w-0 flex-wrap items-baseline gap-x-3 rounded-card text-left ${CARD_LOOK[isRestSelected ? 'selected' : 'other']} ${isRestSelected ? 'px-[11px] py-[5px]' : 'px-3 py-1.5'}`}
        >
          <span className="text-body font-medium">{NOT_IN_A_ROUTE}</span>
          {rest && <span className="text-meta text-muted">{rest}</span>}
        </button>
        <div className="flex flex-wrap items-center gap-2">{tools}</div>
      </div>
      <ScrollRegion label="Flowchart" className="flex flex-auto overflow-x-auto p-5 max-[720px]:p-4">
        {isLoading ? <WaitBars rows={5} className="flex-1" /> : (
          <div inert={isLocked} className="relative m-auto shrink-0" style={{ width: chart.width, height: chart.height }}>
            <svg aria-hidden="true" width={chart.width} height={chart.height} className="pointer-events-none absolute inset-0 overflow-visible">
              {[false, true].map((isOn) => (
                <marker key={String(isOn)} id={`${id}-${isOn}`} viewBox="0 0 6 8" refX="1" refY="4" markerWidth="6" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">
                  <path d="M0 0L6 4L0 8Z" className={isOn ? 'fill-indigo' : 'fill-step'} />
                </marker>
              ))}
              {lines.toSorted((a, b) => Number(a.isOn) - Number(b.isOn)).map(({ from, to, points, isOn }) => (
                <path
                  key={`${from}-${to}`}
                  d={linePath(points)}
                  fill="none"
                  strokeWidth={isOn ? 2 : 1.5}
                  markerEnd={`url(#${id}-${isOn})`}
                  className={isOn ? 'stroke-indigo' : 'stroke-step'}
                />
              ))}
            </svg>
            <ul>
              {[...chart.cards].map(([key, place]) => {
                const route = byKey.get(key)!
                return (
                  <RouteCard
                    key={key}
                    route={route}
                    lines={route.scripts.reduce((sum, script) => sum + (linesOf.get(script) ?? 0), 0)}
                    place={place}
                    width={chart.cardWidth}
                    state={key === selected ? 'selected' : earlier.has(key) ? 'earlier' : null}
                    onSelect={() => onSelect(key)}
                    onAddAfter={() => onAdd(key)}
                    buttonRef={key === selected ? selectedRef : undefined}
                  />
                )
              })}
            </ul>
            <button
              type="button"
              onClick={() => onAdd(null)}
              style={at(chart.add, chart.cardWidth)}
              className="absolute rounded-card border border-dashed border-step text-body text-muted hover:border-indigo hover:text-indigo"
            >
              Add route
            </button>
          </div>
        )}
      </ScrollRegion>
    </Card>
  )
}
