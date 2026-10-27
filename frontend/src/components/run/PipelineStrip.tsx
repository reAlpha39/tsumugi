import { Fragment } from 'react'
import { Check } from 'lucide-react'
import type { JobOut, JobStage, Progress } from '../../types'
import { Card } from '../common/Card'

function stageText(s: JobStage): string {
  const doneStr = (s.done ?? 0).toLocaleString('en-US')
  const totalStr = (s.total ?? 0).toLocaleString('en-US')
  if (s.key === 'qc') {
    return `QC ${doneStr} checked`
  }
  if (s.key === 'rereview') {
    return `Re-review ${totalStr} lines`
  }
  return `${s.label} ${doneStr} of ${totalStr}`
}

/** One line: each stage with its count, then the accepted and needs-you totals. */
export function PipelineStrip({ job, progress }: { job: JobOut | null; progress: Progress | null }) {
  const progressBlock = progress ? (
    <div className="ml-auto flex gap-4 font-medium">
      <span className="text-moss">{`${progress.accepted.toLocaleString('en-US')} accepted`}</span>
      <span className="text-ochre-ink">{`${progress.needs_you.toLocaleString('en-US')} need you`}</span>
    </div>
  ) : null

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
        {progressBlock}
      </Card>
    )
  }

  const isJobDone = job.status === 'done' || job.status === 'done_with_errors'

  return (
    <Card className="flex flex-wrap items-center gap-2.5 px-4 py-2.5">
      {job.stages.map((stage, idx) => {
        const isCurrent = !isJobDone && stage.state === 'current'
        const isDone = stage.state === 'done' || isJobDone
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
              {stageText(stage)}
            </span>
          </Fragment>
        )
      })}
      {progressBlock}
    </Card>
  )
}
