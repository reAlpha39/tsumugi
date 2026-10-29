import type { JobOut, JobStage } from '../../types'

export type { JobStage }

export const STAGES: Record<string, { label: string; text: string; bar: string }> = {
  draft: { label: 'Draft', text: 'text-indigo', bar: 'border-indigo' },
  review: { label: 'Review', text: 'text-indigo', bar: 'border-indigo' },
  fluency: { label: 'Fluency', text: 'text-indigo', bar: 'border-indigo' },
  qc: { label: 'QC', text: 'text-moss', bar: 'border-moss' },
  autofix: { label: 'Auto-fix', text: 'text-indigo', bar: 'border-indigo' }, // like Draft: ochre is for Needs you only
  rereview: { label: 'Re-review', text: 'text-indigo', bar: 'border-indigo' },
  escalate: { label: 'Escalate', text: 'text-indigo', bar: 'border-indigo' }, // like Draft: ochre is for Needs you only
}

/** The word and colours a pipeline stage is shown with. */
export const stageOf = (stage: string) =>
  STAGES[stage] ?? { label: stage.charAt(0).toUpperCase() + stage.slice(1), text: 'text-muted', bar: 'border-rule' }

/** Finds the currently active stage in the job's stages list. */
export function currentStage(job: JobOut | null): JobStage | null {
  if (!job || !job.stages || job.stages.length === 0) return null
  return job.stages.find((s) => s.state === 'current') ?? null
}

export interface BatchWait {
  done: number | null
  total: number | null
}

const DONE_BATCH = new Set(['completed', 'failed', 'expired', 'cancelled'])
const isCount = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)

/**
 * Draft's wait for its OpenRouter batches: progress summed over the batches still out (a null count when any of
 * them reports none), or null when nothing is being waited for. A Stop or a halt leaves a batch row non-terminal,
 * so only a running or paused job counts.
 */
export function batchWait(job: JobOut | null): BatchWait | null {
  if (!job || (job.status !== 'running' && job.status !== 'paused')) return null
  const stage = currentStage(job)?.key ?? job.summary?.stage
  if (stage !== 'draft') return null
  const rows = job.summary?.batch
  if (!Array.isArray(rows)) return null
  const open = rows.filter(
    (r): r is { status: string; done?: unknown; total?: unknown } =>
      typeof r === 'object' && r !== null && typeof (r as { status?: unknown }).status === 'string' && !DONE_BATCH.has((r as { status: string }).status),
  )
  if (open.length === 0) return null
  if (!open.every((r) => isCount(r.done) && isCount(r.total))) return { done: null, total: null }
  return {
    done: open.reduce((sum, r) => sum + (r.done as number), 0),
    total: open.reduce((sum, r) => sum + (r.total as number), 0),
  }
}

/** The wait's figure: "412 of 980", or "in progress" when a batch reports none. */
export const batchFigure = (wait: BatchWait): string =>
  wait.done !== null && wait.total !== null
    ? `${wait.done.toLocaleString('en-US')} of ${wait.total.toLocaleString('en-US')}`
    : 'in progress'

/** The wait as words: "waiting for batch, 412 of 980". */
export const batchWaitText = (wait: BatchWait): string => `waiting for batch, ${batchFigure(wait)}`
