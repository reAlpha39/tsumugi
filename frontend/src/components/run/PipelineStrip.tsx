import { Fragment } from 'react'
import { Check } from 'lucide-react'
import type { JobOut } from '../../types'
import { Card } from '../common/Card'
import { pipelineJudgeCounts } from '../common/judgeCounts'
import { batchWait, fallbackCounts, stageText } from './stages'

/** One line: each stage with its count, then the fallback and judge counts. */
export function PipelineStrip({ job, className = '' }: { job: JobOut | null; className?: string }) {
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
      <Card className={`flex flex-wrap items-center gap-2.5 px-4 py-2.5 ${className}`}>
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
      </Card>
    )
  }

  // The backend marks every stage done only for a finished run; a paused, stopped or failed one keeps its stopped stage `current`.
  const isLive = job.status === 'running' || job.status === 'queued'
  const wait = batchWait(job)

  return (
    <Card className={`flex flex-wrap items-center gap-2.5 px-4 py-2.5 ${className}`}>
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
    </Card>
  )
}
