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
