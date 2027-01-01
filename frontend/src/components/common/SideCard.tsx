import { useId, type JSX, type ReactNode } from 'react'
import { Card } from './Card'
import { ScrollRegion } from './ScrollRegion'
import { WaitBars } from './WaitBars'

export type SideRow = readonly [label: ReactNode, value: ReactNode, tone?: string] // tone: classes of the value

interface SideCardProps {
  title: string
  aside?: ReactNode // at the right of the title
  rows?: SideRow[] | null // null: not read yet, bars stand for them
  empty?: string // in place of no rows
  /** A list under the rows. With one the card fills the rest of its column and the list scrolls. */
  children?: ReactNode
  heightClass?: string // the least height of a card with a list, and the most where one is wanted
}

/** A card of a page's right column. */
export function SideCard({ title, aside, rows, empty, children, heightClass = 'min-h-[260px]' }: SideCardProps): JSX.Element {
  const headingId = useId()
  const fills = Boolean(children)

  let body: ReactNode = null
  if (rows === null) body = <WaitBars rows={3} className="py-2" />
  else if (rows?.length === 0) body = empty && <p className="py-1 text-muted">{empty}</p>
  else if (rows) {
    body = (
      <dl>
        {rows.map(([label, value, tone], i) => (
          <div key={i} className="flex justify-between gap-3 py-1">
            <dt className="text-muted">{label}</dt>
            <dd className={`min-w-0 text-right wrap-anywhere ${tone ?? ''}`}>{value}</dd>
          </div>
        ))}
      </dl>
    )
  }

  return (
    <Card as="section" aria-labelledby={headingId} className={fills ? `flex flex-1 flex-col overflow-hidden ${heightClass}` : 'shrink-0 p-4'}>
      <div className={`flex shrink-0 items-center justify-between gap-2 border-b border-rule ${fills ? 'px-4 py-3' : 'pb-2'}`}>
        <h2 id={headingId} className="text-pane font-semibold">{title}</h2>
        {aside}
      </div>
      {fills ? (
        <>
          {rows !== undefined && <div className="shrink-0 border-b border-rule px-4 py-2">{body}</div>}
          <ScrollRegion label={title} className="flex grow flex-col px-4 focus-visible:-outline-offset-2">{children}</ScrollRegion>
        </>
      ) : (
        <div className="mt-2">{body}</div>
      )}
    </Card>
  )
}
