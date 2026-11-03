import type { JSX } from 'react'
import { Link } from 'react-router'
import { Card } from '../common/Card'
import type { WaitingRow } from './projectList'

export function WaitingCard({ rows }: { rows: WaitingRow[] }): JSX.Element | null {
  if (rows.length === 0) return null
  return (
    <Card as="section" aria-labelledby="waiting" className="border-need-line bg-need-bg px-5 pb-1.5 pt-3.5">
      <h2 id="waiting" className="text-pane font-semibold">Waiting on you</h2>
      <ul className="mt-2">
        {rows.map((row) => {
          const isRun = row.kind === 'running'
          return (
            <li
              key={`${row.project.id}-${row.kind}`}
              className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-0.5 border-t border-need-line py-2 min-[720px]:grid-cols-[120px_160px_1fr_auto]"
            >
              <span className={`inline-flex items-center gap-1.5 font-medium ${isRun ? 'text-indigo' : 'text-ochre-ink'}`}>
                <span aria-hidden="true" className={`h-2 w-2 rounded-full bg-current ${isRun ? 'motion-safe:animate-pulse' : ''}`} />
                {row.label}
              </span>
              <span className="font-medium">{row.project.title}</span>
              <span className="col-span-2 text-muted min-[720px]:col-span-1">{row.detail}</span>
              <Link to={row.to} className="col-span-2 text-indigo hover:underline min-[720px]:col-span-1">{row.link}</Link>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}
