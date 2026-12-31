import type { ReactNode } from 'react'
import type { JobOut, Progress } from '../../types'
import { Card } from '../common/Card'
import { TokenFigures } from '../common/TokenFigures'
import { costText } from '../logs/format'
import { DASH } from './figures'
import { RunFiles } from './RunFiles'
import { StageList } from './StageList'
import { fallbackCounts } from './stages'

type Row = [string, ReactNode, string?]

/** One row per reason the fallback runner answered lines, only for reasons that happened. */
function fallbackRows(job: JobOut | null): Row[] {
  const fb = fallbackCounts(job)
  if (!fb) return []
  const reasons: [string, number][] = [
    ['Fallback after quota', fb.quota],
    ['Fallback after a block', fb.blocked],
    ['Fallback after a failure', fb.failed],
  ]
  return reasons.filter(([, n]) => n > 0).map(([label, n]) => [label, n.toLocaleString('en-US'), 'text-indigo'])
}

/** What the run took, as the server named it at Start. An older run has no names. */
function routeRows(job: JobOut | null): Row[] {
  const names = job?.summary?.scope_names
  return Array.isArray(names) && names.length > 0 && names.every((name) => typeof name === 'string') ? [['Routes', names.join(', ')]] : []
}

/** "This run" totals and per-file progress. */
export function RunSidebar({ job, progress, className = '' }: { job: JobOut | null; progress: Progress | null; className?: string }) {
  const stats = job?.stats
  const latency = stats?.avg_latency_ms
  const rows: Row[] = [
    ...routeRows(job),
    ['Lines processed', stats?.lines_processed],
    ['Accepted so far', stats?.accepted, 'text-moss'],
    ['In Triage', progress?.needs_you, 'text-ochre-ink'],
    ['Retries', stats?.retries],
    ...fallbackRows(job),
    ['Tokens', stats && <TokenFigures key="tokens" stats={stats} empty={DASH} />],
    ['Cost', stats ? costText(stats) : undefined],
    ['Average reply', latency == null ? undefined : `${(latency / 1000).toFixed(1)} s`],
  ]
  return (
    <aside className={`flex min-h-0 flex-col gap-3 max-[720px]:overflow-y-auto ${className}`}>
      <StageList job={job} className="hidden max-[720px]:block" />
      <Card as="section" aria-labelledby="this-run" className="shrink-0 p-4">
        <h2 id="this-run" className="border-b border-rule pb-2 font-semibold text-pane">
          This run
        </h2>
        <dl className="mt-2">
          {rows.map(([label, value, tone]) => (
            <div key={label} className="flex justify-between gap-3 py-1">
              <dt className="text-muted">{label}</dt>
              <dd className={`min-w-0 text-right wrap-anywhere ${tone ?? ''}`}>{value ?? DASH}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <RunFiles job={job} />
    </aside>
  )
}
