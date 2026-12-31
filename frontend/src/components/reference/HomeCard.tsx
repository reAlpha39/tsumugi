import type { JSX, ReactNode } from 'react'
import { Card } from '../common/Card'
import { WaitBars } from '../common/WaitBars'

/** A card of the Reference page; without children it is still loading. A `count` above 0 stands beside the title. */
export function HomeCard({ title, count = 0, children }: { title: string; count?: number; children?: ReactNode }): JSX.Element {
  return (
    <Card as="section" className="flex flex-col gap-2.5 px-5 py-4">
      <h2 className="flex items-center gap-2 text-pane font-semibold">
        {title}
        {count > 0 && (
          <>
            {' '}
            <span className="min-w-5 rounded-full bg-ochre-tint px-1.5 text-center text-meta leading-4 text-ochre-ink">{count.toLocaleString('en-US')}</span>
          </>
        )}
      </h2>
      {children ?? <WaitBars rows={3} />}
    </Card>
  )
}

export function Rows({ rows }: { rows: (readonly [label: string, value: ReactNode])[] }): JSX.Element {
  return (
    <dl className="flex flex-col gap-1">
      {rows.map(([label, value]) => (
        <div key={label} className="grid grid-cols-[112px_minmax(0,1fr)] gap-2">
          <dt className="text-[13px] leading-5 text-muted">{label}</dt>
          <dd className="wrap-anywhere">{value}</dd>
        </div>
      ))}
    </dl>
  )
}
