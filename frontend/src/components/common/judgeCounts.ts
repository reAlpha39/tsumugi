const count = (counts: Record<string, unknown>, key: string) => (typeof counts[key] === 'number' ? (counts[key] as number) : 0)

/** One `Judge: N asked, ...` line from a job's `summary.judge`; null when the run had no judge. */
function judgeLine(raw: unknown, parts: readonly (readonly [key: string, label: string])[]): string | null {
  if (typeof raw !== 'object' || raw === null) return null
  const counts = raw as Record<string, unknown>
  const shown = parts.filter(([key], i) => i === 0 || count(counts, key) > 0).map(([key, label]) => `${count(counts, key).toLocaleString('en-US')} ${label}`)
  return `Judge: ${shown.join(', ')}`
}

/** A pipeline run's judge counts. A pick either added a form, made the entry flexible, or used a form the entry
 * already lists; the last is what `picked` holds beyond the other two. */
export const pipelineJudgeCounts = (summary: Record<string, unknown> | undefined) => {
  const raw = summary?.judge
  if (typeof raw !== 'object' || raw === null) return null
  const counts = raw as Record<string, unknown>
  const listed = Math.max(0, count(counts, 'picked') - count(counts, 'added') - count(counts, 'made_flexible'))
  return judgeLine({ ...counts, listed }, [['asked', 'asked'], ['added', 'added'], ['made_flexible', 'made flexible'], ['listed', 'used a listed form'], ['baseline', 'baseline'], ['suggested', 'suggested'], ['flagged', 'flagged'], ['failed', 'failed']])
}

/** A Reference scan's judge counts. */
export const scanJudgeCounts = (summary: Record<string, unknown> | undefined) =>
  judgeLine(summary?.judge, [['asked', 'asked'], ['accepted', 'accepted'], ['edited', 'edited'], ['flagged', 'flagged'], ['failed', 'failed']])
