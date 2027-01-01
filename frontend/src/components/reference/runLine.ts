import type { PrepareJob } from '../../types'

type JobLike = Pick<PrepareJob, 'status'>

export const isActive = (job: JobLike | null): boolean =>
  job?.status === 'queued' || job?.status === 'running' || job?.status === 'paused'

/** Active, or stopped with its last calls still ending. */
export const isLive = (job: Pick<PrepareJob, 'status' | 'finished_at'> | null): boolean =>
  isActive(job) || (job?.status === 'cancelled' && job.finished_at === null)

export const plural = (n: number, one: string, many: string) => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`

/** What a run does now, as a label and a value. */
export function stepRow(job: PrepareJob): [label: string, value: string] {
  const step = job.summary.step
  if (step?.kind === 'batches' || (!step && job.chunks_total > 0)) {
    return ['Batch', `${job.chunks_done.toLocaleString('en-US')} of ${job.chunks_total.toLocaleString('en-US')}`]
  }
  if (!step) return ['Step', 'Starting']
  const { count } = step
  switch (step.kind) {
    case 'naming': return ['Step', 'Naming speakers']
    case 'judge_terms': return ['Step', count === null ? 'Judging terms' : `Judging ${plural(count, 'term', 'terms')}`]
    case 'judge_styles':
      return ['Step', count === null ? 'Judging speaking styles' : `Judging ${plural(count, 'speaking style', 'speaking styles')}`]
    case 'notes':
      return ['Step', count === null ? 'Reading glossary notes' : `Reading ${plural(count, 'glossary note', 'glossary notes')}`]
  }
}

/** Why a run did not end well; null when it did, or has not ended. */
export function failText(job: PrepareJob): string | null {
  if (job.status === 'failed') return job.error || 'Failed'
  if (job.status === 'done_with_errors' && job.errors > 0) return plural(job.errors, 'batch failed', 'batches failed')
  return null
}
