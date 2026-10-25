import { Check } from 'lucide-react'
import type { JobOut, Progress } from '../../types'
import { Card } from '../common/Card'

/** One line: each stage with its count, then the accepted and needs-you totals. M2 and M3 add their stages here. */
export function PipelineStrip({ job, progress }: { job: JobOut | null; progress: Progress | null }) {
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
      {progress && (
        <div className="ml-auto flex gap-4 font-medium">
          <span className="text-moss">{`${progress.accepted.toLocaleString('en-US')} accepted`}</span>
          <span className="text-ochre-ink">{`${progress.needs_you.toLocaleString('en-US')} need you`}</span>
        </div>
      )}
    </Card>
  )
}
