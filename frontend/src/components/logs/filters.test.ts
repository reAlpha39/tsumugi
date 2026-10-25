import { describe, expect, it } from 'vitest'
import { runItem } from '../../test/factories'
import {
  filterRuns,
  pickRun,
  RUN_FILTERS,
  runChips,
} from './filters'

describe('filters', () => {
  describe('RUN_FILTERS', () => {
    it('defines exactly the 5 status filters in order', () => {
      expect(RUN_FILTERS).toEqual([
        { key: 'all', label: 'All' },
        { key: 'done', label: 'Finished' },
        { key: 'done_with_errors', label: 'Had failures' },
        { key: 'cancelled', label: 'Stopped' },
        { key: 'failed', label: 'Failed' },
      ])
    })
  })

  describe('runChips', () => {
    it('counts runs correctly per status chip', () => {
      const runs = [
        runItem({ id: 5, status: 'running' }),
        runItem({ id: 4, status: 'done' }),
        runItem({ id: 3, status: 'done' }),
        runItem({ id: 2, status: 'done_with_errors' }),
        runItem({ id: 1, status: 'failed' }),
      ]
      expect(runChips(runs)).toEqual([
        { key: 'all', label: 'All', count: 5 },
        { key: 'done', label: 'Finished', count: 2 },
        { key: 'done_with_errors', label: 'Had failures', count: 1 },
        { key: 'cancelled', label: 'Stopped', count: 0 },
        { key: 'failed', label: 'Failed', count: 1 },
      ])
    })

    it('returns zero counts for an empty run list', () => {
      expect(runChips([])).toEqual([
        { key: 'all', label: 'All', count: 0 },
        { key: 'done', label: 'Finished', count: 0 },
        { key: 'done_with_errors', label: 'Had failures', count: 0 },
        { key: 'cancelled', label: 'Stopped', count: 0 },
        { key: 'failed', label: 'Failed', count: 0 },
      ])
    })

    it('counts queued, running, and paused runs only under All', () => {
      const runs = [
        runItem({ id: 3, status: 'queued' }),
        runItem({ id: 2, status: 'running' }),
        runItem({ id: 1, status: 'paused' }),
      ]
      expect(runChips(runs)).toEqual([
        { key: 'all', label: 'All', count: 3 },
        { key: 'done', label: 'Finished', count: 0 },
        { key: 'done_with_errors', label: 'Had failures', count: 0 },
        { key: 'cancelled', label: 'Stopped', count: 0 },
        { key: 'failed', label: 'Failed', count: 0 },
      ])
    })
  })

  describe('filterRuns', () => {
    const runs = [
      runItem({ id: 5, status: 'running' }),
      runItem({ id: 4, status: 'done' }),
      runItem({ id: 3, status: 'done' }),
      runItem({ id: 2, status: 'done_with_errors' }),
      runItem({ id: 1, status: 'failed' }),
    ]

    it('returns every run in given order for "all"', () => {
      expect(filterRuns(runs, 'all')).toEqual(runs)
    })

    it('returns matching status runs for specific filters', () => {
      expect(filterRuns(runs, 'done').map((r) => r.id)).toEqual([4, 3])
      expect(filterRuns(runs, 'done_with_errors').map((r) => r.id)).toEqual([2])
      expect(filterRuns(runs, 'failed').map((r) => r.id)).toEqual([1])
      expect(filterRuns(runs, 'cancelled')).toEqual([])
    })
  })

  describe('pickRun', () => {
    const visible = [runItem({ id: 5 }), runItem({ id: 4 })]

    it('picks the requested id if visible', () => {
      expect(pickRun(visible, 4)).toBe(4)
      expect(pickRun(visible, 5)).toBe(5)
    })

    it('picks the first visible id if requested id is not visible', () => {
      expect(pickRun(visible, 99)).toBe(5)
    })

    it('picks the first visible id if requested id is null', () => {
      expect(pickRun(visible, null)).toBe(5)
    })

    it('returns null when visible list is empty', () => {
      expect(pickRun([], null)).toBe(null)
      expect(pickRun([], 5)).toBe(null)
    })
  })
})
