import { afterEach, beforeEach, describe, expect, it, test } from 'vitest'
import { freezeNow, localIso } from '../../test/clock'
import { job, runItem } from '../../test/factories'
import type { JobStatus } from '../../types'
import {
  formatRun,
  formatStarted,
  isTrimmed,
  linesOf,
  replyText,
  runPill,
  runSummary,
  runTitle,
  startedOf,
  costText,
  tokensText,
} from './format'

describe('format', () => {
  describe('formatStarted', () => {
    beforeEach(() => {
      freezeNow()
    })
    afterEach(() => {
      vi.useRealTimers()
    })

    it('formats today with 24-hour time', () => {
      expect(formatStarted(localIso(9, 26, 6, 44))).toBe('Today 06:44')
    })

    it('formats earlier this year as D Mon HH:mm', () => {
      expect(formatStarted(localIso(9, 25, 6, 12))).toBe('25 Oct 06:12')
    })

    it('inserts the year when the year differs from now', () => {
      expect(formatStarted(new Date(2025, 9, 24, 12, 38).toISOString())).toBe('24 Oct 2025 12:38')
    })

    it('formats midnight with 24-hour zero-padded time', () => {
      expect(formatStarted(localIso(9, 24, 0, 5))).toBe('24 Oct 00:05')
    })
  })

  describe('formatRun', () => {
    beforeEach(() => {
      freezeNow()
    })
    afterEach(() => {
      vi.useRealTimers()
    })

    const at = (day: number, minute: number, second = 0) => new Date(2026, 9, day, 10, minute, second).toISOString()

    it('gives the start and the duration of a run', () => {
      expect(formatRun({ started_at: at(26, 0), finished_at: at(26, 6, 12) })).toBe('Today 10:00, 6 min 12 s')
      expect(formatRun({ started_at: at(24, 0), finished_at: at(24, 0, 25) })).toBe('24 Oct 10:00, 25 s')
    })

    it('leaves the duration out without an end', () => {
      expect(formatRun({ started_at: at(26, 0), finished_at: null })).toBe('Today 10:00')
    })

    it('shows when a run that never started was created', () => {
      expect(formatRun({ started_at: null, created_at: at(26, 0), finished_at: at(26, 1) })).toBe('Today 10:00')
    })

    it('is empty without a start', () => {
      expect(formatRun({ started_at: null, finished_at: at(26, 1) })).toBe('')
    })
  })

  describe('startedOf', () => {
    it('uses started_at when present, else created_at', () => {
      expect(startedOf({ started_at: '2026-10-22T00:00:01Z', created_at: '2026-10-22T00:00:00Z' })).toBe(
        '2026-10-22T00:00:01Z',
      )
      expect(startedOf({ started_at: null, created_at: '2026-10-22T00:00:00Z' })).toBe('2026-10-22T00:00:00Z')
    })
  })

  describe('runTitle', () => {
    it('formats single and multiple files, or just stage label for 0 files', () => {
      expect(runTitle({ stage: 'draft', files: 1 })).toBe('Draft, 1 file')
      expect(runTitle({ stage: 'draft', files: 30 })).toBe('Draft, 30 files')
      expect(runTitle({ stage: 'draft', files: 0 })).toBe('Draft')
      expect(runTitle({ stage: 'qc', files: 2 })).toBe('QC, 2 files')
    })
  })

  describe('runSummary', () => {
    it('formats default run summary', () => {
      expect(runSummary(runItem())).toBe('16 lines, 16 accepted, 25 s')
    })

    it('formats singular line', () => {
      expect(runSummary(runItem({ lines: 1 }))).toBe('1 line, 16 accepted, 25 s')
    })

    it('formats localized lines and accepted numbers', () => {
      expect(runSummary(runItem({ lines: 3556, accepted: 3359 }))).toBe('3,556 lines, 3,359 accepted, 25 s')
    })

    it('drops accepted when null', () => {
      expect(runSummary(runItem({ accepted: null }))).toBe('16 lines, 25 s')
    })

    it('drops duration when finished_at is null', () => {
      expect(runSummary(runItem({ finished_at: null }))).toBe('16 lines, 16 accepted')
    })

    it('measures from created_at when started_at is null', () => {
      expect(runSummary(runItem({ started_at: null }))).toBe('16 lines, 16 accepted, 26 s')
    })
  })

  describe('runPill', () => {
    const statuses: [JobStatus, string, string][] = [
      ['queued', 'indigo', 'Running'],
      ['running', 'indigo', 'Running'],
      ['paused', 'ochre', 'Paused'],
      ['done', 'moss', 'Finished'],
      ['failed', 'crimson', 'Failed'],
    ]

    test.each(statuses)('maps status %s to tone %s and label %s', (status, tone, label) => {
      expect(runPill({ status, pausing: false, finished_at: '2026-10-22T00:00:26Z', failed_chunks: 0 })).toEqual({
        tone,
        label,
      })
    })

    it('says Pausing while a paused run still has calls out', () => {
      expect(runPill({ status: 'paused', pausing: true, finished_at: null, failed_chunks: 0 })).toEqual({ tone: 'ochre', label: 'Pausing' })
    })

    it('formats done_with_errors with how many failures its log lists', () => {
      expect(runPill({ status: 'done_with_errors', pausing: false, finished_at: '2026-10-22T00:00:26Z', failed_chunks: 1 })).toEqual({
        tone: 'ochre',
        label: '1 failure',
      })
      expect(runPill({ status: 'done_with_errors', pausing: false, finished_at: '2026-10-22T00:00:26Z', failed_chunks: 3 })).toEqual({
        tone: 'ochre',
        label: '3 failures',
      })
      expect(runPill({ status: 'done_with_errors', pausing: false, finished_at: '2026-10-22T00:00:26Z', failed_chunks: 0 })).toEqual({
        tone: 'ochre',
        label: 'Had failures',
      })
    })

    it('formats cancelled as Stopped when finished_at is set, or Stopping when null', () => {
      expect(runPill({ status: 'cancelled', pausing: false, finished_at: '2026-10-22T00:00:26Z', failed_chunks: 0 })).toEqual({
        tone: 'neutral',
        label: 'Stopped',
      })
      expect(runPill({ status: 'cancelled', pausing: false, finished_at: null, failed_chunks: 0 })).toEqual({
        tone: 'neutral',
        label: 'Stopping',
      })
    })
  })

  describe('replyText', () => {
    it('formats reply latencies or n/a for null', () => {
      expect(replyText(null)).toBe('n/a')
      expect(replyText(54_000)).toBe('54 s')
      expect(replyText(5_300)).toBe('5.3 s')
      expect(replyText(0)).toBe('0 s')
    })
  })

  describe('tokensText', () => {
    it('formats compact tokens or n/a when either is null', () => {
      expect(tokensText({ tokens_in: 1_200_000, tokens_out: 88_000 })).toBe('1.2M in, 88k out')
      expect(tokensText({ tokens_in: 1_200_000, tokens_out: 88_000, tokens_cached: 700_000 })).toBe('1.2M in (700k cached), 88k out')
      expect(tokensText({ tokens_in: null, tokens_out: 88_000 })).toBe('n/a')
      expect(tokensText({ tokens_in: 1_200_000, tokens_out: null })).toBe('n/a')
      expect(tokensText({ tokens_in: null, tokens_out: null })).toBe('n/a')
    })
  })

  describe('costText', () => {
    it('formats the run cost', () => {
      expect(costText({ cost: 0.04 })).toBe('$0.04')
      expect(costText({ cost: 2.05, batch_cost: 1.84 })).toBe('$2.05 (batch $1.84)')
      expect(costText({ cost: 0.03, cost_partial: true })).toBe('$0.03 + subs')
      expect(costText({ cost: 2.05, batch_cost: 1.84, cost_partial: true })).toBe('$2.05 (batch $1.84) + subs')
      expect(costText({ cost: 0.0042 })).toBe('$0.0042')
    })
    it('rounds sub-cent costs to two significant figures', () => {
      expect(costText({ cost: 0.00999 })).toBe('$0.01')
      expect(costText({ cost: 0.01 })).toBe('$0.01')
      expect(costText({ cost: 0.005 })).toBe('$0.005')
      expect(costText({ cost: 0.00004 })).toBe('<$0.0001')
      expect(costText({ cost: 1e-7 })).toBe('<$0.0001')
    })
    it('shows zero cost', () => {
      expect(costText({ cost: 0 })).toBe('$0.00')
    })
    it('shows a dash when no call reported a cost, whatever the batch says', () => {
      expect(costText({ cost: null })).toBe('–')
      expect(costText({ cost: null, batch_cost: 0 })).toBe('–')
    })
    it('old figures without cost show a dash', () => {
      expect(costText({})).toBe('–')
    })
    it('leaves out the batch part when it is null', () => {
      expect(costText({ cost: 0.5, batch_cost: null })).toBe('$0.50')
    })
  })

  describe('linesOf', () => {
    it('sums total lines across files', () => {
      const j = job({
        files: [
          { path: 'a', total: 10, processed: 10 },
          { path: 'b', total: 5, processed: 5 },
        ],
      })
      expect(linesOf(j)).toBe(15)
      expect(linesOf(job({ files: [] }))).toBe(0)
    })
  })

  describe('isTrimmed', () => {
    it('is true only when summary.trimmed === true', () => {
      expect(isTrimmed(job({ summary: { trimmed: true } }))).toBe(true)
      expect(isTrimmed(job({ summary: { trimmed: 'yes' } }))).toBe(false)
      expect(isTrimmed(job({ summary: {} }))).toBe(false)
      expect(isTrimmed(job({ summary: { trimmed: false } }))).toBe(false)
    })
  })
})
