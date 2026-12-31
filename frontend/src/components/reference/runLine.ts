import type { AuditJob, PrepareJob } from '../../types'

export interface RunLine { text: string; tone: 'muted' | 'crimson'; logs: boolean }

type JobLike = Pick<PrepareJob, 'status'>

export const isActive = (job: JobLike | null): boolean =>
  job?.status === 'queued' || job?.status === 'running' || job?.status === 'paused'

/** Active, or stopped with its last calls still ending. */
export const isLive = (job: Pick<PrepareJob, 'status' | 'finished_at'> | null): boolean =>
  isActive(job) || (job?.status === 'cancelled' && job.finished_at === null)

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`
const muted = (text: string): RunLine => ({ text, tone: 'muted', logs: false })
const withRunner = (text: string, runner: string | undefined) => (runner ? `${text} · ${runner}` : text)

function auditLine(audit: AuditJob): RunLine {
  const batch = audit.chunks_total > 0 ? ` · Batch ${audit.chunks_done} of ${audit.chunks_total}` : ''
  return muted(withRunner(`Auditing terms${batch}`, audit.summary.step?.runner ?? audit.runner?.name))
}

function stepLine(job: PrepareJob): RunLine {
  const step = job.summary.step
  if (!step) return muted('Starting')
  const { runner, count } = step
  switch (step.kind) {
    case 'naming': return muted(withRunner('Naming speakers', runner))
    case 'batches': return muted(withRunner(`Batch ${job.chunks_done} of ${job.chunks_total}`, runner))
    case 'judge_terms': return muted(withRunner(count === null ? 'Judging terms' : `Judging ${plural(count, 'term', 'terms')}`, runner))
    case 'judge_styles':
      return muted(withRunner(count === null ? 'Judging speaking styles' : `Judging ${plural(count, 'speaking style', 'speaking styles')}`, runner))
  }
}

function endedLine(job: PrepareJob): RunLine | null {
  if (job.status === 'cancelled') {
    const atBatch = job.summary.step?.kind === 'batches' && job.chunks_total > 0
    return muted(atBatch ? `Stopped at batch ${job.chunks_done} of ${job.chunks_total}` : 'Stopped')
  }
  if ((job.status === 'failed' || job.status === 'done_with_errors') && job.errors > 0) {
    return { text: plural(job.errors, 'batch failed', 'batches failed'), tone: 'crimson', logs: true }
  }
  if (job.status === 'failed') return { text: 'Failed', tone: 'crimson', logs: true }
  return null
}

/** The status line under the Reference title; null when there is nothing to say. */
export function runLine(job: PrepareJob | null, audit: AuditJob | null): RunLine | null {
  if (audit && isActive(audit)) return auditLine(audit)
  if (!job) return null
  return isActive(job) ? stepLine(job) : endedLine(job)
}
