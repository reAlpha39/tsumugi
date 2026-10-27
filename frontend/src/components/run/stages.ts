const STAGES: Record<string, { label: string; text: string; bar: string }> = {
  draft: { label: 'Draft', text: 'text-indigo', bar: 'border-indigo' },
  qc: { label: 'QC', text: 'text-moss', bar: 'border-moss' },
  autofix: { label: 'Auto-fix', text: 'text-indigo', bar: 'border-indigo' }, // like Draft: ochre is for Needs you only
}

/** The word and colours a pipeline stage is shown with. */
export const stageOf = (stage: string) =>
  STAGES[stage] ?? { label: stage.charAt(0).toUpperCase() + stage.slice(1), text: 'text-muted', bar: 'border-rule' }
