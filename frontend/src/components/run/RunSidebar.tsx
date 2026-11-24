import type { JobOut, Progress } from '../../types'
import { Card } from '../common/Card'
import { costText } from '../logs/format'
import { compact, DASH } from './figures'
import { RunFiles } from './RunFiles'
import { StageList } from './StageList'

function tokens(job: JobOut | null): string {
  const tin = job?.stats.tokens_in
  const tout = job?.stats.tokens_out
  return tin == null || tout == null ? DASH : `${compact(tin)} in, ${compact(tout)} out`
}

/** "This run" totals and per-file progress. */
export function RunSidebar({ job, progress, className = '' }: { job: JobOut | null; progress: Progress | null; className?: string }) {
  const stats = job?.stats
  const latency = stats?.avg_latency_ms
  const rows: [string, string | number | undefined, string?][] = [
    ['Lines processed', stats?.lines_processed],
    ['Accepted so far', stats?.accepted, 'text-moss'],
    ['In triage', progress?.needs_you, 'text-ochre-ink'],
    ['Retries', stats?.retries],
    ['Tokens', tokens(job)],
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
            <div key={label} className="flex justify-between py-1">
              <dt className="text-muted">{label}</dt>
              <dd className={tone}>{value ?? DASH}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <RunFiles job={job} />
    </aside>
  )
}
