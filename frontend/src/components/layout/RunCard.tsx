import type { JSX } from 'react'
import { Link } from 'react-router'
import { batchFigure } from '../run/stages'
import type { RunStatus } from './useRunStatus'

const WORDS = { running: 'Running', pausing: 'Pausing', paused: 'Paused', stopping: 'Stopping' }
const DOTS = {
  running: 'bg-indigo-solid motion-safe:animate-pulse',
  pausing: 'bg-ochre motion-safe:animate-pulse',
  paused: 'bg-ochre',
  stopping: 'bg-step motion-safe:animate-pulse',
}

export function RunCard({ slug, status }: { slug: string; status: RunStatus }): JSX.Element | null {
  if (status.state === 'idle' || status.state === 'unknown') {
    return null
  }

  const stage = status.stage ? status.stage.charAt(0).toUpperCase() + status.stage.slice(1) : ''
  // While Draft waits for a batch the bar follows the batch count (none known: an empty bar).
  const known = status.batch ? status.batch.done !== null && status.batch.total !== null : true
  const barNow = status.batch ? (status.batch.done ?? 0) : status.processed
  const barMax = status.batch ? (status.batch.total ?? 0) : status.total
  const percent = known && barMax > 0 ? Math.min(100, Math.max(0, (barNow / barMax) * 100)) : 0
  const progressText = status.batch
    ? batchFigure(status.batch)
    : status.total === 0
      ? 'Starting'
      : `${status.processed.toLocaleString('en-US')} of ${status.total.toLocaleString('en-US')} lines`

  return (
    <Link
      to={`/p/${slug}/pipeline`}
      className="block rounded-card border border-rule bg-paper p-3 text-ink transition-colors hover:bg-surface"
    >
      <div className="flex items-center justify-between text-body">
        <div className="flex items-center gap-2">
          <span className={`h-2 w-2 rounded-full ${DOTS[status.state]}`} aria-hidden="true" />
          <span className="font-medium">{WORDS[status.state]}</span>
        </div>
        {stage ? <span className="text-meta text-muted">{status.batch ? `${stage}, waiting for batch` : stage}</span> : null}
      </div>
      <div
        role="progressbar"
        aria-label="Run progress"
        aria-valuemin={0}
        aria-valuemax={barMax}
        aria-valuenow={barNow}
        className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-rule"
      >
        <div
          className="h-full rounded-full bg-indigo-solid transition-all"
          style={{ width: `${percent}%` }}
        />
      </div>
      <p className="mt-1.5 text-meta text-muted">{progressText}</p>
    </Link>
  )
}

export function RunMark({ status }: { status: RunStatus }): JSX.Element | null {
  if (status.state === 'idle' || status.state === 'unknown') return null
  return <span role="img" aria-label={`Run ${status.state}`} className={`absolute right-1 top-0 size-2 rounded-full wide:hidden ${DOTS[status.state]}`} />
}
