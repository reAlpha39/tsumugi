import type { JobOut, Progress } from '../../types'
import { Card } from '../common/Card'
import { RunFiles } from './RunFiles'

const DASH = '–'

function compact(n: number): string {
  if (n >= 1e6) return `${+(n / 1e6).toFixed(1)}M`
  if (n >= 1e3) return `${+(n / 1e3).toFixed(1)}k`
  return String(n)
}

function tokens(job: JobOut | null): string {
  const tin = job?.stats.tokens_in
  const tout = job?.stats.tokens_out
  return tin == null || tout == null ? DASH : `${compact(tin)} in, ${compact(tout)} out`
}

/** "This run" totals and per-file progress. */
export function RunSidebar({ job, progress }: { job: JobOut | null; progress: Progress | null }) {
  const stats = job?.stats
  const latency = stats?.avg_latency_ms
  const rows: [string, string | number | undefined, string?][] = [
    ['Lines processed', stats?.lines_processed],
    ['Accepted so far', stats?.accepted, 'text-moss'],
    ['Need you', progress?.needs_you, 'text-ochre-ink'],
    ['Retries', stats?.retries],
    ['Tokens', tokens(job)],
    ['Average reply', latency == null ? undefined : `${(latency / 1000).toFixed(1)} s`],
  ]
  return (
    <aside className="flex min-h-0 flex-col gap-3">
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
