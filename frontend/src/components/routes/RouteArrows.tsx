import { useId, type JSX } from 'react'
import { linePath, type RouteLayout } from './routeLayout'

/** The arrows of a chart; those between two routes that are read are marked, and drawn on top. */
export function RouteArrows({ chart, isRead }: { chart: RouteLayout; isRead: (key: number) => boolean }): JSX.Element {
  const id = useId()
  const lines = chart.lines.map((line) => ({ ...line, isOn: isRead(line.from) && isRead(line.to) }))
  return (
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
  )
}
