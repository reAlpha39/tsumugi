import { describe, expect, it } from 'vitest'
import { runItem } from '../../test/factories'
import { filterRuns, KIND_LABELS, kindChips } from './filters'

describe('run kinds', () => {
  it('labels every kind', () => {
    expect(KIND_LABELS).toEqual({
      pipeline: 'Pipeline',
      prepare: 'Reference',
      audit: 'Audit terms',
      names: 'Name speakers',
      extract: 'Extract',
    })
  })

  it('counts each kind, All first', () => {
    const runs = [
      runItem({ id: 3, kind: 'prepare' }),
      runItem({ id: 2, kind: 'prepare' }),
      runItem({ id: 1, kind: 'extract' }),
    ]
    expect(kindChips(runs)).toEqual([
      { key: 'all', label: 'All', count: 3 },
      { key: 'pipeline', label: 'Pipeline', count: 0 },
      { key: 'prepare', label: 'Reference', count: 2 },
      { key: 'audit', label: 'Audit terms', count: 0 },
      { key: 'names', label: 'Name speakers', count: 0 },
      { key: 'extract', label: 'Extract', count: 1 },
    ])
  })

  it('combines the status and kind filters', () => {
    const runs = [
      runItem({ id: 3, kind: 'prepare', status: 'failed' }),
      runItem({ id: 2, kind: 'prepare', status: 'done' }),
      runItem({ id: 1, kind: 'pipeline', status: 'failed' }),
    ]
    expect(filterRuns(runs, 'failed', 'prepare').map((r) => r.id)).toEqual([3])
    expect(filterRuns(runs, 'all', 'prepare').map((r) => r.id)).toEqual([3, 2])
    expect(filterRuns(runs, 'failed').map((r) => r.id)).toEqual([3, 1])
  })
})
