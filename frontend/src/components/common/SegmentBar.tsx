import { Link } from 'react-router'

export interface Segment {
  key: string
  label: string
  color: string
  count: number
  to?: string
}

/** A segment's share of the bar; an empty project gives 0, never NaN. */
const widthOf = (count: number, total: number): string => `${total === 0 ? 0 : Math.round((count / total) * 10000) / 100}%`

/** One bar split into segments, and a legend that carries the counts as text. */
export function SegmentBar({ segments, total }: { segments: Segment[]; total: number }) {
  return (
    <>
      <div aria-hidden="true" className="mt-3 flex h-2 overflow-hidden rounded-full bg-rule">
        {segments.map(({ key, color, count }) => (
          <span key={key} data-segment={key} className={`h-full ${color}`} style={{ width: widthOf(count, total) }} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-meta text-muted">
        {segments.map(({ key, label, color, count, to }) => (
          <li key={key} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${color}`} />
            {to ? (
              <Link to={to} className="text-indigo underline">
                {label}
              </Link>
            ) : (
              <span>{label}</span>
            )}
            <span className="font-medium text-ink">{count.toLocaleString('en-US')}</span>
          </li>
        ))}
      </ul>
    </>
  )
}
