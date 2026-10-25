import { describe, expect, it } from 'vitest'
import { localIso } from '../../test/clock'
import { ev } from '../../test/factories'
import type { EventOut, JobLogEntry } from '../../types'
import { buildFailures, lineIdsText } from './failures'

const e = (id: number, kind: string, o: Partial<EventOut> = {}): EventOut =>
  ev({ id, kind, created_at: localIso(9, 24, 12, id), ...o })

const entry = (line_ids: number[], error: string): JobLogEntry => ({ line_ids, error })

describe('failures', () => {
  describe('buildFailures', () => {
    it('ties a failed chunk to its retries by chunk_index', () => {
      const log = [entry([5, 6], 'Runner error: HTTP 500')]
      const events = [
        e(1, 'chunk_sent', { data: { chunk_index: 3, file: 'a.ks' } }),
        e(2, 'retry', { line_ids: [], data: { chunk_index: 3 } }),
        e(3, 'retry', { line_ids: [5, 6], data: { chunk_index: 3 } }),
        e(4, 'failed', {
          line_ids: [5, 6],
          message: 'Lines #5, #6 failed: Runner error: HTTP 500',
          data: { chunk_index: 3, note: 'Runner error: HTTP 500', detail: 'agy said no' },
        }),
        e(5, 'retry', { line_ids: [9], data: { chunk_index: 4 } }),
      ]

      const result = buildFailures(log, events)
      expect(result).toHaveLength(2)

      expect(result[0]).toEqual({
        key: 'failed-0',
        kind: 'failed',
        chunk: 3,
        file: 'a.ks',
        lineIds: [5, 6],
        error: 'Runner error: HTTP 500',
        detail: 'agy said no',
        at: events[3].created_at,
        steps: [events[1], events[2]],
      })

      expect(result[1]).toMatchObject({
        kind: 'recovered',
        chunk: 4,
        lineIds: [9],
      })
    })

    it('without a chunk_index it falls back to overlapping line ids', () => {
      const log = [entry([5, 6], 'Runner error: HTTP 500')]
      const events = [
        e(1, 'chunk_sent', { data: { file: 'a.ks' } }),
        e(2, 'retry', { line_ids: [] }),
        e(3, 'retry', { line_ids: [5, 6] }),
        e(4, 'failed', {
          line_ids: [5, 6],
          message: 'Lines #5, #6 failed: Runner error: HTTP 500',
          data: { note: 'Runner error: HTTP 500', detail: 'agy said no' },
        }),
        e(5, 'retry', { line_ids: [9] }),
      ]

      const result = buildFailures(log, events)
      expect(result).toHaveLength(2)

      expect(result[0]).toEqual({
        key: 'failed-0',
        kind: 'failed',
        chunk: null,
        file: null,
        lineIds: [5, 6],
        error: 'Runner error: HTTP 500',
        detail: 'agy said no',
        at: events[3].created_at,
        steps: [events[2]],
      })

      expect(result[1]).toMatchObject({
        kind: 'recovered',
        chunk: null,
        lineIds: [9],
      })
    })

    it('an empty line_ids overlaps nothing', () => {
      const log = [entry([], 'Internal error: boom')]
      const failedEv = e(1, 'failed', {
        line_ids: [],
        message: 'Run failed: Internal error: boom',
        data: { note: 'Internal error: boom' },
      })
      const retryEv = e(2, 'retry', { line_ids: [1, 2] })

      const result = buildFailures(log, [failedEv, retryEv])
      expect(result).toHaveLength(2)

      expect(result[0]).toEqual({
        key: 'failed-0',
        kind: 'run',
        chunk: null,
        file: null,
        lineIds: [],
        error: 'Internal error: boom',
        detail: null,
        at: failedEv.created_at,
        steps: [],
      })

      expect(result[1]).toMatchObject({
        kind: 'recovered',
        chunk: null,
        lineIds: [1, 2],
      })
    })

    it('a run-level entry pairs by the event message too', () => {
      const log = [entry([], 'Run stopped: agy kept failing')]
      const failedEv = e(1, 'failed', {
        line_ids: [],
        message: 'Run stopped: agy kept failing',
        data: { note: 'agy kept failing' },
      })

      const result = buildFailures(log, [failedEv])
      expect(result).toHaveLength(1)
      expect(result[0].at).toBe(failedEv.created_at)
      expect(result[0].kind).toBe('run')
    })

    it("a recovered chunk is the ladder's steps and is not a failure", () => {
      const r1 = e(1, 'retry', { line_ids: [1, 2, 3], data: { chunk_index: 7 } })
      const r2 = e(2, 'retry', { line_ids: [1, 2], data: { chunk_index: 7 } })
      const r3 = e(3, 'retry', { line_ids: [], data: { chunk_index: 7 } })

      const result = buildFailures([], [r2, r1, r3])
      expect(result).toHaveLength(1)
      expect(result[0]).toEqual({
        key: 'recovered-1',
        kind: 'recovered',
        chunk: 7,
        file: null,
        lineIds: [1, 2, 3],
        error: null,
        detail: null,
        at: r1.created_at,
        steps: [r1, r2, r3],
      })
    })

    it('runner retries alone are not a recovered chunk', () => {
      const r1 = e(1, 'retry', { line_ids: [], data: { chunk_index: 7 } })
      const r2 = e(2, 'retry', { line_ids: [], data: { chunk_index: 8 } })

      const result = buildFailures([], [r1, r2])
      expect(result).toEqual([])
    })

    it('events with no chunk_index group by overlap', () => {
      const r1 = e(1, 'retry', { line_ids: [1, 2, 3] })
      const r2 = e(2, 'retry', { line_ids: [1, 2] })
      const r3 = e(3, 'retry', { line_ids: [10, 11] })

      const result = buildFailures([], [r1, r2, r3])
      expect(result).toHaveLength(2)
      expect(result[0].lineIds).toEqual([1, 2, 3])
      expect(result[1].lineIds).toEqual([10, 11])
    })

    it('a run pruned before the change lists its saved log', () => {
      const log = [entry([4, 5], 'No reply within 600 s.'), entry([], 'Run stopped: x')]

      const result = buildFailures(log, [])
      expect(result).toEqual([
        {
          key: 'failed-0',
          kind: 'failed',
          chunk: null,
          file: null,
          lineIds: [4, 5],
          error: 'No reply within 600 s.',
          detail: null,
          at: null,
          steps: [],
        },
        {
          key: 'failed-1',
          kind: 'run',
          chunk: null,
          file: null,
          lineIds: [],
          error: 'Run stopped: x',
          detail: null,
          at: null,
          steps: [],
        },
      ])
    })

    it('a failed event with no log entry is not a failure', () => {
      const ev1 = e(1, 'failed', { line_ids: [1, 2], message: 'Err', data: { note: 'Err' } })
      const result = buildFailures([], [ev1])
      expect(result).toEqual([])
    })

    it('two entries with the same lines and error pair with two events', () => {
      const log = [entry([1, 2], 'timeout'), entry([1, 2], 'timeout')]
      const f1 = e(4, 'failed', { line_ids: [1, 2], message: 'timeout', data: { note: 'timeout' } })
      const f2 = e(8, 'failed', { line_ids: [1, 2], message: 'timeout', data: { note: 'timeout' } })

      const result = buildFailures(log, [f1, f2])
      expect(result).toHaveLength(2)
      expect(result[0].at).toBe(f1.created_at)
      expect(result[1].at).toBe(f2.created_at)
    })

    it("a chunk with two failures shows the chunk's retries under both", () => {
      const log = [entry([1, 2], 'x'), entry([3, 4], 'y')]
      const r = e(1, 'retry', { line_ids: [1, 2], data: { chunk_index: 5 } })
      const f1 = e(2, 'failed', { line_ids: [1, 2], message: 'x', data: { note: 'x', chunk_index: 5 } })
      const f2 = e(3, 'failed', { line_ids: [3, 4], message: 'y', data: { note: 'y', chunk_index: 5 } })

      const result = buildFailures(log, [r, f1, f2])
      expect(result).toHaveLength(2)
      expect(result[0].steps).toEqual([r])
      expect(result[1].steps).toEqual([r])
    })

    it('entries are ordered by their events, saved-log-only ones last', () => {
      const log = [entry([10, 11], 'f1'), entry([20, 21], 'f2-saved-only')]
      const recoveredRetry = e(2, 'retry', { line_ids: [1, 2] })
      const failedEv = e(6, 'failed', { line_ids: [10, 11], message: 'f1', data: { note: 'f1' } })

      const result = buildFailures(log, [failedEv, recoveredRetry])
      expect(result).toHaveLength(3)
      expect(result[0].kind).toBe('recovered')
      expect(result[0].lineIds).toEqual([1, 2])
      expect(result[1].kind).toBe('failed')
      expect(result[1].lineIds).toEqual([10, 11])
      expect(result[2].kind).toBe('failed')
      expect(result[2].lineIds).toEqual([20, 21])
      expect(result[2].at).toBeNull()
    })
  })

  describe('lineIdsText', () => {
    it('formats small list as #4, #5', () => {
      expect(lineIdsText([4, 5])).toBe('#4, #5')
    })

    it('formats 107 ids with default max 8 and and 99 more', () => {
      const ids = Array.from({ length: 107 }, (_, i) => i + 1)
      expect(lineIdsText(ids)).toBe('#1, #2, #3, #4, #5, #6, #7, #8 and 99 more')
    })

    it('formats exactly 8 ids without and', () => {
      const ids = [1, 2, 3, 4, 5, 6, 7, 8]
      expect(lineIdsText(ids)).toBe('#1, #2, #3, #4, #5, #6, #7, #8')
    })

    it('formats empty array as empty string', () => {
      expect(lineIdsText([])).toBe('')
    })

    it('formats with custom max', () => {
      expect(lineIdsText([1, 2, 3], 2)).toBe('#1, #2 and 1 more')
    })
  })
})
