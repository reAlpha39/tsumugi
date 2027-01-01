import type { JobOut, JobStage } from '../../types'

export type { JobStage }

export const STAGES: Record<string, { label: string; text: string; bar: string }> = {
  draft: { label: 'Draft', text: 'text-indigo', bar: 'border-indigo' },
  review: { label: 'Review', text: 'text-indigo', bar: 'border-indigo' },
  fluency: { label: 'Fluency', text: 'text-indigo', bar: 'border-indigo' },
  qc: { label: 'QC', text: 'text-moss', bar: 'border-moss' },
  autofix: { label: 'Auto-fix', text: 'text-indigo', bar: 'border-indigo' }, // like Draft: ochre is for Triage only
  route_review: { label: 'Read-through', text: 'text-indigo', bar: 'border-indigo' },
  rereview: { label: 'Re-review', text: 'text-indigo', bar: 'border-indigo' },
  escalate: { label: 'Escalate', text: 'text-indigo', bar: 'border-indigo' }, // like Draft: ochre is for Triage only
  rereview_check: { label: 'Verify', text: 'text-indigo', bar: 'border-indigo' },
  tm: { label: 'Repeated scene', text: 'text-indigo', bar: 'border-indigo' }, // a copy, not a stage of the run
}

/** The word and colours a pipeline stage is shown with. */
export const stageOf = (stage: string) =>
  STAGES[stage] ?? { label: (stage.charAt(0).toUpperCase() + stage.slice(1)).replaceAll('_', ' '), text: 'text-muted', bar: 'border-rule' }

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

// The stages that can go by batch; the re-review (`rereview`) never does.
const BATCH_STAGES = new Set(['draft', 'review', 'fluency'])

/**
 * The wait for a batch stage's OpenRouter batches (Draft, Review or Fluency, never the re-review): progress summed
 * over the batches still out (a null count when any of them reports none), or null when nothing is being waited for.
 * A Stop or a halt leaves a batch row non-terminal, so only a running or paused job counts.
 */
export function batchWait(job: JobOut | null): BatchWait | null {
  if (!job || (job.status !== 'running' && job.status !== 'paused')) return null
  const stage = currentStage(job)?.key ?? job.summary?.stage
  if (typeof stage !== 'string' || !BATCH_STAGES.has(stage)) return null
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

/** The count a stage shows beside its label: "4 of 10", "3,152 checked", "3,152 lines", "Skipped", or null when it has none yet. */
export function stageCount(s: JobStage, wait: BatchWait | null = null): string | null {
  const count = (n: number) => n.toLocaleString('en-US')
  if (wait && BATCH_STAGES.has(s.key) && s.state === 'current') return batchWaitText(wait)
  if (s.state === 'skipped') return 'Skipped'
  if (s.key === 'qc') return `${count(s.done ?? 0)} checked`
  // A null total means the stage does not know its count yet: no count, not a count of 0.
  if (s.total === null) return null
  if (s.key === 'rereview' && s.done === null) return `${count(s.total)} lines` // a run from before its count
  return `${count(s.done ?? 0)} of ${count(s.total)}`
}

/** A stage's label and count on one line: "Review 4 of 10", or "Draft · waiting for batch, 412 of 980". */
export function stageText(s: JobStage, wait: BatchWait | null = null): string {
  if (s.state === 'skipped') return `${s.label} skipped`
  const count = stageCount(s, wait)
  if (count === null) return s.label
  return wait && BATCH_STAGES.has(s.key) && s.state === 'current' ? `${s.label} · ${count}` : `${s.label} ${count}`
}

export interface FallbackCounts {
  answered: number
  blocked: number
  failed: number
  quota: number // lines sent there because the stage runner was out of quota; 0 for a run from before the count
}

/** Narrow `summary.fallback` (typed loosely) to its counts; null when the run never used the fallback runner. */
export function fallbackCounts(job: JobOut | null): FallbackCounts | null {
  const f = job?.summary?.fallback
  if (typeof f !== 'object' || f === null) return null
  const { answered, blocked, failed, quota } = f as Record<string, unknown>
  const n = (v: unknown) => (typeof v === 'number' ? v : 0)
  return { answered: n(answered), blocked: n(blocked), failed: n(failed), quota: n(quota) }
}
