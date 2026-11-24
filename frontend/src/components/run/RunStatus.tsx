import { Check } from 'lucide-react'
import type { JSX } from 'react'
import type { JobOut } from '../../types'
import { Card } from '../common/Card'
import { pipelineJudgeCounts } from '../common/judgeCounts'
import { batchWait, currentStage, fallbackCounts, fallbackText, stageCount } from './stages'

const fmt = (n: number) => n.toLocaleString('en-US')

/** A thin progress bar; `fill` is the fill's colour class. `total` null means the count is not known yet. */
function Bar({ label, done, total, fill }: { label: string; done: number; total: number | null; fill: string }) {
  const pct = total ? Math.min(100, Math.round((done / total) * 100)) : 0
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuenow={done}
      aria-valuemax={total ?? undefined}
      className="h-1.5 rounded-full bg-paper"
    >
      <div className={`h-full rounded-full ${fill}`} style={{ width: `${pct}%` }} />
    </div>
  )
}

/** The phone's status card: the stage the run is in, its place among the stages, its count and a bar. */
export function RunStatus({ job, className = '' }: { job: JobOut | null; className?: string }): JSX.Element | null {
  if (!job) return null

  const isLive = job.status === 'running' || job.status === 'queued'
  const stages = job.stages ?? []
  const stage = currentStage(job) ?? stages[0] ?? null
  const allDone = stages.length > 0 && stages.every((s) => s.state === 'done')

  let head: JSX.Element
  let bar: JSX.Element
  if (allDone) {
    const lines = job.files.reduce((sum, file) => sum + file.total, 0)
    head = (
      <>
        <span className="inline-flex items-center gap-1.5 text-ink">
          <Check size={16} className="text-moss" aria-label="done" />
          {`All ${stages.length} stages done`}
        </span>
        <span className="text-muted">{`${fmt(lines)} lines`}</span>
      </>
    )
    bar = <Bar label="All stages" done={1} total={1} fill="bg-moss" />
  } else {
    const label = stage?.label ?? 'Draft'
    const wait = batchWait(job)
    // While Draft waits for a batch the bar follows the batch count (none known: an empty bar), like the nav card.
    const onWait = wait !== null && stage?.key === 'draft' && stage.state === 'current'
    const done = onWait ? (wait.done ?? 0) : stage ? (stage.done ?? 0) : job.stats.lines_processed
    const total = onWait ? wait.total : stage ? stage.total : job.files.reduce((sum, file) => sum + file.total, 0)
    const count = stage ? stageCount(stage, wait) : `${fmt(done)} of ${fmt(total ?? 0)}`
    head = (
      <>
        <span className="flex items-baseline gap-2">
          <span className={isLive ? 'font-medium text-indigo' : 'text-ink'}>{label}</span>
          {stage && <span className="text-muted">{`stage ${stages.indexOf(stage) + 1} of ${stages.length}`}</span>}
        </span>
        {count && <span className="text-muted">{count}</span>}
      </>
    )
    bar = <Bar label={label} done={done} total={total} fill={isLive ? 'bg-indigo-solid' : 'bg-step'} />
  }

  const fb = fallbackCounts(job)
  const judge = pipelineJudgeCounts(job.summary)

  return (
    <Card as="section" aria-label="Run status" className={`flex-col gap-2 px-4 py-3 ${className}`}>
      <div className="flex items-baseline justify-between gap-2 text-sm">{head}</div>
      {bar}
      {fb && (
        <span className="text-indigo text-meta">{fallbackText(fb)}</span>
      )}
      {judge && <span className="text-indigo text-meta">{judge}</span>}
    </Card>
  )
}
