import type { JSX } from 'react'
import { Link } from 'react-router'
import type { OverviewData, OverviewRun, UsageRow, WaitingItem } from '../../types'
import { Pill } from '../common/Pill'
import { SideCard, type SideRow } from '../common/SideCard'
import { TokenFigure, TokenFigures } from '../common/TokenFigures'
import { WaitBars } from '../common/WaitBars'
import { elapsedOf, formatStarted, runPill, startedOf } from '../logs/format'
import { DASH, formatElapsed } from '../run/figures'
import { costText, readsAsZero, rowCost, stagesText } from './format'

const WAITING: Record<WaitingItem['kind'], [label: string, page: string]> = {
  triage: ['Triage', 'triage'],
  reference: ['Reference', 'reference'],
  spot_check: ['Spot-check', 'spot-check'],
  patch: ['Patch', 'patch'],
}

function waitingRow(slug: string, item: WaitingItem): SideRow {
  const [label, page] = WAITING[item.kind]
  const link = (
    <Link to={`/p/${slug}/${page}`} className="font-medium text-indigo hover:underline">
      {label}
    </Link>
  )
  if (item.kind === 'patch') return [link, item.reason === 'stale' ? 'Out of date' : 'Not built']
  return [link, (item.count ?? 0).toLocaleString('en-US'), 'font-semibold text-ochre-ink']
}

function LastRun({ data }: { data: OverviewData | null }) {
  const run: OverviewRun | null = data?.last_run ?? null
  const pill = run && runPill({ ...run, failed_chunks: 0 })
  const rows: SideRow[] = run
    ? [
        ['Started', formatStarted(startedOf(run))],
        // Without a start, elapsedOf would count from the creation time.
        ['Took', (run.started_at && elapsedOf(run)) || DASH],
        // A run that has just started has counted nothing yet.
        ['Lines', run.lines ? run.lines.toLocaleString('en-US') : DASH],
        ['Tokens', run.tokens_in || run.tokens_out ? <TokenFigures key="tokens" stats={run} empty={DASH} /> : DASH],
      ]
    : []
  return (
    <SideCard
      title="Last run"
      empty="No runs yet."
      aside={pill && <Pill tone={pill.tone} className="-my-px">{pill.label}</Pill>}
      rows={data && rows}
    />
  )
}

function usageTotals({ totals }: OverviewData['usage']): SideRow[] {
  const rows: SideRow[] = []
  if (totals.runs) rows.push(['Total runs', totals.runs.toLocaleString('en-US')])
  if (totals.run_seconds >= 1) rows.push(['Total time', formatElapsed(totals.run_seconds * 1000)])
  if (totals.tokens_in || totals.tokens_out) rows.push(['Total tokens', <TokenFigures key="tokens" stats={totals} empty={DASH} />])
  if (totals.cost !== null && !readsAsZero(totals.cost)) rows.push(['Total cost', costText(totals.cost, totals.cost_complete)])
  return rows
}

function UsageLine({ row }: { row: UsageRow }) {
  const note = row.stages.length > 0 ? stagesText(row.stages) : (row.detail ?? '')
  return (
    <li className="py-2">
      <div className="flex justify-between gap-3">
        <span className="truncate" title={row.label}>{row.label}</span>
        <span className="shrink-0">{!readsAsZero(row.cost) && rowCost(row)}</span>
      </div>
      <div className="flex justify-between gap-3 text-meta text-muted">
        <span className="truncate" title={note}>{note}</span>
        <span className="flex shrink-0 gap-x-2">
          <TokenFigure kind="in" n={row.tokens_in} />
          <TokenFigure kind="out" n={row.tokens_out} />
        </span>
      </div>
    </li>
  )
}

function UsageList({ rows }: { rows: UsageRow[] }) {
  if (rows.length === 0) return <p className="py-3 text-muted">No usage yet.</p>
  return (
    <ul className="divide-y divide-rule">
      {rows.map((row) => <UsageLine key={row.id} row={row} />)}
    </ul>
  )
}

function Usage({ usage }: { usage: OverviewData['usage'] | undefined }) {
  const totals = usage && usageTotals(usage)
  return (
    <SideCard title="Usage" rows={totals?.length ? totals : undefined}>
      {usage ? <UsageList rows={usage.rows} /> : <WaitBars rows={3} className="py-3" />}
    </SideCard>
  )
}

/** Overview's right column; `data` is null before the first read. */
export function SideColumn({ slug, data }: { slug: string; data: OverviewData | null }): JSX.Element {
  return (
    <aside className="flex min-h-0 min-w-0 flex-col gap-3">
      <SideCard
        title="Waiting for you"
        empty="Nothing is waiting for you."
        rows={data && data.waiting.map((item) => waitingRow(slug, item))}
      />
      <LastRun data={data} />
      <Usage usage={data?.usage} />
    </aside>
  )
}
