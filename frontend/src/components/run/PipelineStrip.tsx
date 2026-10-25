import { Check } from 'lucide-react'
import type { JobOut, Progress } from '../../types'

/** One line: each stage with its count, then the accepted and needs-you totals. M2 and M3 add their stages here. */
export function PipelineStrip({ job, progress }: { job: JobOut | null; progress: Progress | null }) {
  const processed = job?.stats.lines_processed ?? 0
  const total = job?.files.reduce((sum, file) => sum + file.total, 0) ?? 0
  const running = job?.status === 'running' || job?.status === 'queued'
  const done = job?.status === 'done' || job?.status === 'done_with_errors'

  return (
    <div className="flex items-center gap-3 border-b border-rule px-6 py-2">
      <span className={`inline-flex items-center gap-1 ${running ? 'font-medium text-indigo' : ''}`}>
        {done && <Check size={14} className="text-moss" aria-label="done" />}
        Draft {processed} of {total}
      </span>
      <span className="text-muted" aria-hidden="true">
        ›
      </span>
      <span>QC {processed} checked</span>
      {progress && (
        <span className="ml-auto flex gap-4">
          <span className="text-moss">{progress.accepted} accepted</span>
          <span className="text-ochre-ink">{progress.needs_you} need you</span>
        </span>
      )}
    </div>
  )
}
