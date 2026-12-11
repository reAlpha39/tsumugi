import type { Chip } from '../common/FilterChips'
import type { RunKind, RunListItem } from '../../types'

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

export type KindFilter = 'all' | RunKind

export const KIND_LABELS: Record<RunKind, string> = {
  pipeline: 'Pipeline',
  prepare: 'Reference',
  audit: 'Audit terms',
  names: 'Name speakers',
  extract: 'Extract',
}

export function kindChips(runs: RunListItem[]): Chip[] {
  const kinds = Object.keys(KIND_LABELS) as RunKind[]
  return [
    { key: 'all', label: 'All', count: runs.length },
    ...kinds.map((kind) => ({ key: kind, label: KIND_LABELS[kind], count: runs.filter((r) => r.kind === kind).length })),
  ]
}

export function filterRuns(runs: RunListItem[], filter: RunFilter, kind: KindFilter = 'all'): RunListItem[] {
  return runs.filter((r) => (filter === 'all' || r.status === filter) && (kind === 'all' || r.kind === kind))
}

export function pickRun(visible: RunListItem[], picked: number | null): number | null {
  if (picked !== null && visible.some((r) => r.id === picked)) {
    return picked
  }
  return visible.length > 0 ? visible[0].id : null
}
