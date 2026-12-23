import { Card } from '../common/Card'
import { TokenFigure, TokenFigures } from '../common/TokenFigures'
import { DASH, formatElapsed } from '../run/figures'
import type { OverviewData, UsageRow } from '../../types'
import { costText, plural, rowCost, stagesText } from './format'

const COLUMNS = '@min-[640px]:grid-cols-[minmax(0,1fr)_5rem_5rem_5rem_7rem]'
const FIGURE = '@min-[640px]:text-right'

function UsageLine({ row }: { row: UsageRow }) {
  const note = row.stages.length > 0 ? stagesText(row.stages) : (row.detail ?? '')
  return (
    <li className={`grid grid-cols-1 gap-x-3 gap-y-0.5 py-2 text-body ${COLUMNS}`}>
      <div className="flex min-w-0 items-baseline gap-2">
        <span className="min-w-0 truncate font-medium" title={row.label}>
          {row.label}
        </span>
        {note && (
          <span className="min-w-0 shrink-[3] truncate text-muted" title={note}>
            {note}
          </span>
        )}
      </div>
      <div className="flex flex-wrap gap-x-3 text-muted @min-[640px]:contents">
        <span className={FIGURE}>{row.calls === null ? DASH : plural(row.calls, 'call', 'calls')}</span>
        <span className={FIGURE}><TokenFigure kind="in" n={row.tokens_in} /></span>
        <span className={FIGURE}><TokenFigure kind="out" n={row.tokens_out} /></span>
        <span className={`${FIGURE} text-ink`}>{rowCost(row)}</span>
      </div>
    </li>
  )
}

/** What the project has spent: one totals line, then a row per runner and per special source. */
export function UsageCard({ usage }: { usage: OverviewData['usage'] }) {
  const { totals, rows } = usage
  return (
    <Card as="section" aria-labelledby="overview-usage" className="px-5 py-4">
      <h3 id="overview-usage" className="text-pane font-semibold">
        Usage
      </h3>
      <p className="mt-2 text-body">
        {`${plural(totals.runs, 'run', 'runs')}, ${formatElapsed(totals.run_seconds * 1000)}, `}
        <TokenFigures stats={totals} empty={DASH} />
        {rows.length > 0 && `, ${costText(totals.cost, totals.cost_complete)}`}
      </p>
      {rows.length === 0 ? (
        <p className="mt-2 text-body text-muted">No usage yet.</p>
      ) : (
        <ul className="mt-2 divide-y divide-rule border-t border-rule">
          {rows.map((row) => (
            <UsageLine key={row.id} row={row} />
          ))}
        </ul>
      )}
    </Card>
  )
}
