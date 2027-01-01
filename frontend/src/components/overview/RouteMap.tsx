import { useEffect, useId, useRef, type JSX } from 'react'
import { Link } from 'react-router'
import type { OverviewFile } from '../../types'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import { RouteArrows } from '../routes/RouteArrows'
import { linesText, scriptsText } from '../routes/routeText'
import { CARD_LOOK, layOut, MAP_SIZES } from '../routes/routeLayout'
import { above, type DraftRoute } from '../routes/routesDraft'
import { useWidth } from '../routes/useWidth'
import { sumOf, type Sum } from './figures'
import { LinesBar } from './LinesBar'

/** Narrower than this the map is one route a row, as on Reference, Routes. */
const FLOWCHART = 560
/** Room left beside a card that is brought into view. */
const MARGIN = 20
/** Kept free for a scrollbar that takes width (Windows), or scrolling down also scrolls sideways. */
const SCROLLBAR = 12

const count = (n: number): string => n.toLocaleString('en-US')

/** How far to scroll to show what lies from `start` to `end`; its start wins when it does not fit. */
function toShow(start: number, end: number, viewStart: number, viewEnd: number): number {
  const back = start - MARGIN - viewStart
  if (back < 0) return back
  return Math.max(0, Math.min(back, end + MARGIN - viewEnd))
}

function CardBody({ name, sum }: { name: string; sum: Sum }) {
  return (
    <>
      <span className="flex w-full justify-between gap-2 text-body">
        <span title={name} className="truncate font-medium">{name}</span>
        {sum.triage > 0 && (
          <span className="font-semibold text-ochre-ink" title={`${count(sum.triage)} in Triage`}>
            {count(sum.triage)}
            <span className="sr-only"> in Triage</span>
          </span>
        )}
      </span>
      {sum.lines > 0 && (
        <>
          <LinesBar sum={sum} className="mt-1 mb-[5px] shrink-0" />
          <span className="w-full truncate text-meta text-muted">{linesText(sum.lines)}</span>
        </>
      )}
    </>
  )
}

interface RouteMapProps {
  slug: string
  draft: DraftRoute[]
  files: Map<number, OverviewFile>
  /** The number of scripts in no route. */
  restCount: number
  /** A route's name; null: the scripts in no route. */
  picked: string | null
  onPick: (name: string | null) => void
}

/** The routes in story order, each with how far it is. */
export function RouteMap({ slug, draft, files, restCount, picked, onPick }: RouteMapProps): JSX.Element {
  const headingId = useId()
  const [sizeRef, width] = useWidth()
  const regionRef = useRef<HTMLDivElement>(null)
  const pickedRef = useRef<HTMLLIElement>(null)
  const isTree = width < FLOWCHART
  const padding = isTree ? 16 : 20
  const chart = layOut(draft, Math.max(280, width - 2 * padding - SCROLLBAR), isTree, MAP_SIZES)
  const byKey = new Map(draft.map((route) => [route.key, route]))
  const pickedKey = draft.find((route) => route.name === picked)?.key
  const earlier = pickedKey === undefined ? new Set<number>() : above(draft, pickedKey)
  const isRead = (key: number) => key === pickedKey || earlier.has(key)
  const isMeasured = width > 0
  const [x, y] = (pickedKey === undefined ? undefined : chart.cards.get(pickedKey)) ?? []

  // Only the map scrolls, never the page; and only when the pick or its card's place changes, not on every read.
  useEffect(() => {
    const region = regionRef.current
    const card = pickedRef.current
    if (!isMeasured || !region || !card) return
    const view = region.getBoundingClientRect()
    const box = card.getBoundingClientRect()
    region.scrollLeft += toShow(box.left, box.right, view.left, view.right)
    region.scrollTop += toShow(box.top, box.bottom, view.top, view.bottom)
  }, [isMeasured, picked, x, y])

  return (
    <Card as="section" aria-labelledby={headingId} className="flex max-h-[55%] shrink-0 flex-col overflow-hidden max-[1000px]:max-h-none">
      <div className="flex shrink-0 items-center justify-between gap-3 border-b border-rule px-4 py-3">
        <h2 id={headingId} className="text-pane font-semibold">Routes</h2>
        <div className="flex items-center gap-4 text-meta text-muted">
          {restCount > 0 && (
            <button type="button" aria-pressed={picked === null} onClick={() => onPick(null)} className={picked === null ? 'font-medium text-indigo' : 'hover:text-ink'}>
              {`${scriptsText(restCount)} not in a route`}
            </button>
          )}
          <Link to={`/p/${slug}/reference?tab=routes`} className="font-medium text-indigo hover:underline">Edit</Link>
        </div>
      </div>
      <div ref={sizeRef} className="flex min-h-0 flex-col">
        <ScrollRegion label="Route map" data-layout-scroll innerRef={regionRef} className={`flex overflow-x-auto ${isTree ? 'p-4' : 'p-5'}`}>
          <div className="relative m-auto shrink-0" style={{ width: chart.width, height: chart.height }}>
            <RouteArrows chart={chart} isRead={isRead} />
            <ul>
              {[...chart.cards].map(([key, [left, top]]) => {
                const route = byKey.get(key)!
                const sum = sumOf(route.scripts.flatMap((id) => files.get(id) ?? []))
                const isPicked = key === pickedKey
                const look = CARD_LOOK[isPicked ? 'selected' : earlier.has(key) ? 'earlier' : 'other']
                return (
                  <li key={key} ref={isPicked ? pickedRef : undefined} className="absolute" style={{ left, top, width: chart.cardWidth, height: MAP_SIZES.cardHeight }}>
                    <button
                      type="button"
                      data-layout-multiline
                      aria-pressed={isPicked}
                      title={sum.lines > 0 ? `${count(sum.done)} of ${count(sum.lines)} lines done` : undefined}
                      onClick={() => onPick(route.name)}
                      className={`flex size-full flex-col rounded-card text-left ${look} ${isPicked ? 'px-[9px] py-[6px]' : 'px-2.5 py-[7px]'}`}
                    >
                      <CardBody name={route.name} sum={sum} />
                    </button>
                  </li>
                )
              })}
            </ul>
          </div>
        </ScrollRegion>
      </div>
    </Card>
  )
}
