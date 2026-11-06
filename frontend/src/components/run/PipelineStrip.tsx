import { Fragment } from 'react'
import { Check } from 'lucide-react'
import type { JobOut, JobStage, Progress } from '../../types'
import { Card } from '../common/Card'
import { pipelineJudgeCounts } from '../common/judgeCounts'
import { batchWait, batchWaitText, type BatchWait } from './stages'

function stageText(s: JobStage, wait: BatchWait | null = null): string {
  const count = (n: number) => n.toLocaleString('en-US')
  if (wait && s.key === 'draft' && s.state === 'current') return `${s.label} · ${batchWaitText(wait)}`
  if (s.key === 'qc') return `QC ${count(s.done ?? 0)} checked`
  // A null total means the stage does not know its count yet: print the label, not a count of 0.
  if (s.total === null) return s.label
  if (s.key === 'rereview') return `Re-review ${count(s.total)} lines`
  return `${s.label} ${count(s.done ?? 0)} of ${count(s.total)}`
}

/** Narrow `summary.fallback` (typed loosely) to its counts; null when the run never used the fallback runner. */
function fallbackCounts(job: JobOut | null) {
  const f = job?.summary?.fallback
  if (typeof f !== 'object' || f === null) return null
  const { answered, blocked, failed } = f as Record<string, unknown>
  const n = (v: unknown) => (typeof v === 'number' ? v : 0)
  return { answered: n(answered), blocked: n(blocked), failed: n(failed) }
}

/** One line: each stage with its count, then the accepted and needs-you totals. */
export function PipelineStrip({ job, progress }: { job: JobOut | null; progress: Progress | null }) {
  const progressBlock = progress ? (
    <div className="ml-auto flex gap-4 font-medium">
      <span className="text-moss">{`${progress.accepted.toLocaleString('en-US')} accepted`}</span>
      <span className="text-ochre-ink">{`${progress.needs_you.toLocaleString('en-US')} in triage`}</span>
    </div>
  ) : null

  const fb = fallbackCounts(job)
  const fallbackBlock = fb ? (
    <span>
      <span className="text-indigo">{`${fb.answered.toLocaleString('en-US')} answered by fallback`}</span>{' '}
      <span className="text-indigo">{`(${fb.blocked} blocked, ${fb.failed} failed)`}</span>
    </span>
  ) : null

  const judge = pipelineJudgeCounts(job?.summary)
  const judgeBlock = judge ? <span className="text-indigo">{judge}</span> : null

  if (!job?.stages || job.stages.length === 0) {
    const processed = (job?.stats.lines_processed ?? 0).toLocaleString('en-US')
    const total = (job?.files.reduce((sum, file) => sum + file.total, 0) ?? 0).toLocaleString('en-US')
    const running = job?.status === 'running' || job?.status === 'queued'
    const done = job?.status === 'done' || job?.status === 'done_with_errors'

    return (
      <Card className="flex flex-wrap items-center gap-2.5 px-4 py-2.5">
        <span
          className={`inline-flex items-center gap-1 rounded-control px-2.5 py-0.5 ${
            running ? 'bg-indigo-tint font-medium text-indigo' : 'text-muted'
          }`}
        >
          {done && <Check size={14} className="text-moss" aria-label="done" />}
          {`Draft ${processed} of ${total}`}
        </span>
        <span className="text-muted" aria-hidden="true">
          ›
        </span>
        <span className="rounded-control px-2.5 py-0.5 text-muted">{`QC ${processed} checked`}</span>
        {fallbackBlock}
        {judgeBlock}
        {progressBlock}
      </Card>
    )
  }

  // The backend marks every stage done only for a finished run; a paused, stopped or failed one keeps its stopped stage `current`.
  const isLive = job.status === 'running' || job.status === 'queued'
  const wait = batchWait(job)

  return (
    <Card className="flex flex-wrap items-center gap-2.5 px-4 py-2.5">
      {job.stages.map((stage, idx) => {
        const isCurrent = isLive && stage.state === 'current'
        const isDone = stage.state === 'done'
        return (
          <Fragment key={stage.key}>
            {idx > 0 && (
              <span className="text-muted" aria-hidden="true">
                ›
              </span>
            )}
            <span
              className={`inline-flex items-center gap-1 rounded-control px-2.5 py-0.5 ${
                isCurrent ? 'bg-indigo-tint font-medium text-indigo' : 'text-muted'
              }`}
            >
              {isDone && <Check size={14} className="text-moss" aria-label="done" />}
              {stageText(stage, wait)}
            </span>
          </Fragment>
        )
      })}
      {fallbackBlock}
      {judgeBlock}
      {progressBlock}
    </Card>
  )
}
