/** One `Judge: N asked, ...` line from a job's `summary.judge`; null when the run had no judge. */
function judgeLine(raw: unknown, parts: readonly (readonly [key: string, label: string])[]): string | null {
  if (typeof raw !== 'object' || raw === null) return null
  const counts = raw as Record<string, unknown>
  const n = (key: string) => (typeof counts[key] === 'number' ? (counts[key] as number) : 0)
  const shown = parts.filter(([key], i) => i === 0 || n(key) > 0).map(([key, label]) => `${n(key).toLocaleString('en-US')} ${label}`)
  return `Judge: ${shown.join(', ')}`
}

/** A pipeline run's judge counts; `picked` is left out because it equals added plus made flexible. */
export const pipelineJudgeCounts = (summary: Record<string, unknown> | undefined) =>
  judgeLine(summary?.judge, [['asked', 'asked'], ['added', 'added'], ['made_flexible', 'made flexible'], ['baseline', 'baseline'], ['suggested', 'suggested'], ['flagged', 'flagged'], ['failed', 'failed']])

/** A Reference scan's judge counts. */
export const scanJudgeCounts = (summary: Record<string, unknown> | undefined) =>
  judgeLine(summary?.judge, [['asked', 'asked'], ['accepted', 'accepted'], ['edited', 'edited'], ['flagged', 'flagged'], ['failed', 'failed']])
