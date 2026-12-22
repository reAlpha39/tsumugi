import type { JSX, ReactNode } from 'react'
import type { Reasoning, RunnerView } from '../../../types'
import { Card } from '../../common/Card'
import { Pager } from '../../common/Pager'
import { pageOf } from '../../common/paging'
import { Pill } from '../../common/Pill'
import { SortHeading, type SortDir } from '../../common/SortHeading'
import { SELECT } from '../../common/controls'
import { secondaryButton } from '../../common/buttons'
import { hostOf, RUNNER_SORTS, usedBy, type RunnerSortKey } from './runnerForm'

const REASONING_LABELS: Record<Reasoning, string> = { default: 'Default', off: 'Off', low: 'Low', medium: 'Medium', high: 'High', xhigh: 'Extra high', max: 'Max' }

// Between 720 and 960 px the number columns and Reasoning fold into the Model cell; below 720 px each row stacks.
const NUM = '@max-[960px]:hidden'
const CELL = 'border-b border-rule px-3 py-2.5 align-middle whitespace-nowrap @max-[720px]:border-0 @max-[720px]:min-w-0 @max-[720px]:p-0 @max-[720px]:whitespace-normal'
// The mockup's td.full: these cells wrap once the table folds; the model text itself stays ellipsized.
const FULL = '@max-[960px]:whitespace-normal @max-[720px]:col-span-full'
const HEAD = 'border-b border-rule px-3 py-2.5 text-left text-meta font-medium whitespace-nowrap text-muted'
const DASH = <span className="text-muted">–</span>

function Row({ runner, stageRunners, flash, onEdit }: { runner: RunnerView; stageRunners: Record<string, string>; flash: boolean; onEdit: (name: string, opener: HTMLElement) => void }): JSX.Element {
  const isApi = runner.type === 'api'
  const reasoning = runner.type === 'agy' ? null : REASONING_LABELS[runner.reasoning]
  // An agy runner shows no flags: its json_mode is a placeholder the backend ignores.
  const flags = isApi ? [
    runner.json_mode && 'JSON',
    runner.json_mode && runner.structured_output && 'Schema',
    runner.batch && 'Batch',
    runner.has_key ? 'Key saved' : 'No key',
  ].filter(Boolean).join(' · ') : ''
  const used = usedBy(runner.name, stageRunners)
  return (
    <tr className={`@max-[720px]:grid @max-[720px]:grid-cols-[minmax(0,1fr)_auto] @max-[720px]:gap-x-2 @max-[720px]:gap-y-0.5 @max-[720px]:border-b @max-[720px]:border-rule @max-[720px]:px-4 @max-[720px]:py-3 hover:bg-paper @max-[720px]:last:border-b-0 @min-[720px]:last:[&>td]:border-b-0 ${flash ? 'bg-moss-tint' : ''}`}>
      <td className={CELL}>
        <div className="max-w-48 truncate font-medium text-ink @max-[720px]:max-w-none" title={runner.name}>{runner.name}</div>
        <div className="max-w-48 truncate text-meta text-muted @max-[720px]:max-w-none" title={runner.base_url ?? undefined}>{isApi ? `API · ${hostOf(runner.base_url ?? '')}` : runner.type.toUpperCase()}</div>
      </td>
      <td className={`${CELL} ${FULL}`}>
        <div className="max-w-48 truncate @max-[960px]:max-w-55 @max-[720px]:max-w-none" title={runner.model}>{runner.model}</div>
        {(flags || reasoning) && (
          <div className="text-meta text-muted">
            {flags}
            {reasoning && <span className="hidden @max-[960px]:inline">{flags ? ' · ' : ''}{reasoning} reasoning</span>}
          </div>
        )}
        <div className="hidden text-meta text-muted @max-[960px]:block">Parallel {runner.max_concurrency} · Lines {runner.chunk_size} · Timeout {runner.timeout_s}s</div>
      </td>
      <td className={`${CELL} ${NUM} text-right tabular-nums`}>{runner.max_concurrency}</td>
      <td className={`${CELL} ${NUM} text-right tabular-nums`}>{runner.chunk_size}</td>
      <td className={`${CELL} ${NUM} text-right tabular-nums`}>{runner.timeout_s}</td>
      <td className={`${CELL} ${NUM}`}>{reasoning ?? DASH}</td>
      <td className={`${CELL} ${FULL}`}>
        {used.length > 0 ? (
          <div className="flex min-w-35 flex-wrap gap-1 whitespace-normal">
            {used.map((label) => <Pill key={label} tone="indigo">{label}</Pill>)}
          </div>
        ) : <span className="text-muted @max-[720px]:hidden">–</span>}
      </td>
      <td className={`${CELL} text-right @max-[720px]:col-start-2 @max-[720px]:row-start-1`}>
        <button type="button" aria-label={`Edit ${runner.name}`} className={secondaryButton} onClick={(e) => onEdit(runner.name, e.currentTarget)}>Edit</button>
      </td>
    </tr>
  )
}

interface RunnerTableProps {
  runners: RunnerView[]
  stageRunners: Record<string, string>
  /** The runner just saved or added; its row is tinted. */
  flash: string | null
  sort: RunnerSortKey
  dir: SortDir
  onSort: (key: RunnerSortKey) => void
  page: number
  size: number
  onPage: (page: number) => void
  onSize: (size: number) => void
  onEdit: (name: string, opener: HTMLElement) => void
  /** At the right of the card's top row. */
  actions: ReactNode
}

/** The runners, one page at a time. Read-only: Edit hands the runner to the popup. */
export function RunnerTable({ runners, stageRunners, flash, sort, dir, onSort, page, size, onPage, onSize, onEdit, actions }: RunnerTableProps): JSX.Element {
  const paged = pageOf(runners, page, size)
  const heading = { sort, dir, onSort }
  return (
    <Card className="@container shrink-0 overflow-hidden p-0">
      <div className="flex items-center gap-3 border-b border-rule p-3 @max-[720px]:px-4">
        {runners.length > 0 && (
          <select aria-label="Sort" value={sort} onChange={(e) => onSort(e.target.value as RunnerSortKey)} className={`${SELECT} hidden w-full min-w-0 @min-[720px]:w-60 @max-[960px]:block`}>
            {RUNNER_SORTS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        )}
        <div className="ml-auto shrink-0">{actions}</div>
      </div>
      {runners.length === 0 ? <p className="p-3 text-muted @max-[720px]:px-4">No runners yet.</p> : <>
      <table className="w-full border-collapse text-left @max-[720px]:block">
        <thead className="@max-[720px]:hidden">
          <tr>
            <SortHeading label="Name" sortKey="name" className={HEAD} {...heading} />
            <SortHeading label="Model" sortKey="model" className={HEAD} {...heading} />
            <SortHeading label="Parallel" sortKey="parallel" className={`${HEAD} ${NUM} text-right`} end {...heading} />
            <SortHeading label="Lines" sortKey="lines" className={`${HEAD} ${NUM} text-right`} end {...heading} />
            <SortHeading label="Timeout" sortKey="timeout" className={`${HEAD} ${NUM} text-right`} end {...heading} />
            <th className={`${HEAD} ${NUM}`}>Reasoning</th>
            <SortHeading label="Used by" sortKey="used" className={HEAD} {...heading} />
            <th className={HEAD}><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody className="@max-[720px]:block">
          {paged.rows.map((r) => (
            <Row key={r.name} runner={r} stageRunners={stageRunners} flash={flash === r.name} onEdit={onEdit} />
          ))}
        </tbody>
      </table>
      <Pager paged={paged} count={runners.length} size={size} onPage={onPage} onSize={onSize} />
      </>}
    </Card>
  )
}
