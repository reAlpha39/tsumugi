import type { Chip } from '../common/FilterChips'
import type { RunListItem } from '../../types'

export type RunFilter = 'all' | 'done' | 'done_with_errors' | 'cancelled' | 'failed'

export const RUN_FILTERS: { key: RunFilter; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'done', label: 'Finished' },
  { key: 'done_with_errors', label: 'Had failures' },
  { key: 'cancelled', label: 'Stopped' },
  { key: 'failed', label: 'Failed' },
]

export function runChips(runs: RunListItem[]): Chip[] {
  return RUN_FILTERS.map(({ key, label }) => ({
    key,
    label,
    count: key === 'all' ? runs.length : runs.filter((r) => r.status === key).length,
  }))
}

export function filterRuns(runs: RunListItem[], filter: RunFilter): RunListItem[] {
  if (filter === 'all') return runs
  return runs.filter((r) => r.status === filter)
}

export function pickRun(visible: RunListItem[], picked: number | null): number | null {
  if (picked !== null && visible.some((r) => r.id === picked)) {
    return picked
  }
  return visible.length > 0 ? visible[0].id : null
}
