import type { PillTone } from '../common/Pill'
import { compact, DASH, formatElapsed } from '../run/figures'
import { stageOf } from '../run/stages'
import type { JobOut, JobStats, RunListItem } from '../../types'

export type LogsView = 'decisions' | 'failures' | 'verbose'

export const startedOf = (run: { started_at: string | null; created_at: string }): string =>
  run.started_at ?? run.created_at

const TIME = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const DATE_SHORT = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' })

export function formatStarted(iso: string, now: Date = new Date()): string {
  const d = new Date(iso)
  const isSameDay =
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()

  if (isSameDay) {
    return `Today ${TIME.format(d)}`
  }

  if (d.getFullYear() === now.getFullYear()) {
    return `${DATE_SHORT.format(d)} ${TIME.format(d)}`
  }

  return `${DATE_SHORT.format(d)} ${d.getFullYear()} ${TIME.format(d)}`
}

/** "Today 10:00, 6 min 12 s"; no duration without both times, nothing without a start. */
export function formatRun(run: { started_at: string | null; created_at?: string; finished_at: string | null }): string {
  const begun = run.started_at ?? run.created_at
  if (!begun) return ''
  const started = formatStarted(begun)
  if (run.started_at === null || run.finished_at === null) return started
  return `${started}, ${formatElapsed(Date.parse(run.finished_at) - Date.parse(run.started_at))}`
}

export function runTitle(run: Pick<RunListItem, 'stage' | 'files'>): string {
  const { label } = stageOf(run.stage)
  if (run.files === 0) return label
  return `${label}, ${run.files} ${run.files === 1 ? 'file' : 'files'}`
}

export function runSummary(run: RunListItem): string {
  const parts: string[] = []
  parts.push(run.lines === 1 ? '1 line' : `${run.lines.toLocaleString('en-US')} lines`)
  if (run.accepted !== null) {
    parts.push(`${run.accepted.toLocaleString('en-US')} accepted`)
  }
  const elapsed = elapsedOf(run)
  if (elapsed !== null) parts.push(elapsed)
  return parts.join(', ')
}

export function elapsedOf(run: Pick<RunListItem, 'started_at' | 'created_at' | 'finished_at'>): string | null {
  if (run.finished_at === null) return null
  return formatElapsed(new Date(run.finished_at).getTime() - new Date(startedOf(run)).getTime())
}

export interface RunPill {
  tone: PillTone
  label: string
}

/** How many entries the run's Failures view lists. Not chunks: a line that a reply left out has an entry of its own. */
export const failuresText = (count: number): string => `${count} ${count === 1 ? 'failure' : 'failures'}`

export function runPill(run: Pick<RunListItem, 'status' | 'pausing' | 'finished_at' | 'failed_chunks'>): RunPill {
  switch (run.status) {
    case 'queued':
    case 'running':
      return { tone: 'indigo', label: 'Running' }
    case 'paused':
      return { tone: 'ochre', label: run.pausing ? 'Pausing' : 'Paused' }
    case 'done':
      return { tone: 'moss', label: 'Finished' }
    case 'done_with_errors':
      if (run.failed_chunks === 0) {
        return { tone: 'ochre', label: 'Had failures' }
      }
      return {
        tone: 'ochre',
        label: failuresText(run.failed_chunks),
      }
    case 'cancelled':
      if (run.finished_at === null) {
        return { tone: 'neutral', label: 'Stopping' }
      }
      return { tone: 'neutral', label: 'Stopped' }
    case 'failed':
      return { tone: 'crimson', label: 'Failed' }
  }
}

export const replyText = (ms: number | null): string =>
  ms === null ? 'n/a' : `${+(ms / 1000).toFixed(1)} s`

export const tokensText = (stats: Pick<JobStats, 'tokens_in' | 'tokens_out' | 'tokens_cached'>): string =>
  stats.tokens_in === null || stats.tokens_out === null
    ? 'n/a'
    : `${compact(stats.tokens_in)} in${stats.tokens_cached == null ? '' : ` (${compact(stats.tokens_cached)} cached)`}, ${compact(stats.tokens_out)} out`

function usd(n: number): string {
  if (n >= 0.01) return `$${n.toFixed(2)}`
  if (n <= 0) return '$0.00'
  const r = Number(n.toPrecision(2)) // two significant figures, so 0.00999 becomes 0.01
  if (r >= 0.01) return `$${r.toFixed(2)}`
  return r < 0.0001 ? '<$0.0001' : `$${r}`
}

/** "$2.05 (batch $1.84)", "$0.03 + subs" when some calls run on a subscription (agy, Codex) and report no cost, a dash when none do. */
export const costText = (
  stats: Pick<JobStats, 'cost' | 'batch_cost' | 'cost_partial'>,
): string => {
  if (typeof stats.cost !== 'number') return DASH
  const batch = typeof stats.batch_cost === 'number' ? ` (batch ${usd(stats.batch_cost)})` : ''
  return `${usd(stats.cost)}${batch}${stats.cost_partial ? ' + subs' : ''}`
}

export const linesOf = (job: JobOut): number =>
  job.files.reduce((sum, f) => sum + f.total, 0)

export const isTrimmed = (job: JobOut): boolean =>
  job.summary.trimmed === true
