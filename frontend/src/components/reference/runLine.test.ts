import type { AuditJob, PrepareJob } from '../../types'
import { isLive, runLine } from './runLine'

const job = (over: Partial<PrepareJob> = {}): PrepareJob => ({
  id: 1, status: 'done', chunks_done: 0, chunks_total: 0, started_at: null, finished_at: null, summary: {}, errors: 0, error: null, ...over,
})
const audit = (over: Partial<AuditJob> = {}): AuditJob => job(over) as AuditJob

test.each([
  [{ kind: 'naming' }, 'Naming speakers · neon'],
  [{ kind: 'batches' }, 'Batch 3 of 12 · neon'],
  [{ kind: 'judge_terms', count: 1 }, 'Judging 1 term · neon'],
  [{ kind: 'judge_terms', count: 5 }, 'Judging 5 terms · neon'],
  [{ kind: 'judge_styles', count: 1 }, 'Judging 1 speaking style · neon'],
  [{ kind: 'judge_styles', count: 4 }, 'Judging 4 speaking styles · neon'],
])('a running step reads %o', (step, text) => {
  expect(runLine(job({ status: 'running', chunks_done: 3, chunks_total: 12, summary: { step: { runner: 'neon', count: null, ...step } as never } }), null)?.text).toBe(text)
})

test('a queued or paused job without a step reads Starting', () => {
  expect(runLine(job({ status: 'queued' }), null)?.text).toBe('Starting')
  expect(runLine(job({ status: 'paused' }), null)?.text).toBe('Starting')
})

test('stopped, failed and auditing lines', () => {
  expect(runLine(job({ status: 'cancelled', chunks_done: 3, chunks_total: 12, summary: { step: { kind: 'batches', runner: 'r', count: null } } }), null)?.text).toBe('Stopped at batch 3 of 12')
  expect(runLine(job({ status: 'cancelled', summary: { step: { kind: 'naming', runner: 'r', count: null } } }), null)?.text).toBe('Stopped')
  expect(runLine(job({ status: 'cancelled', chunks_total: 0, summary: { step: { kind: 'batches', runner: 'r', count: null } } }), null)?.text).toBe('Stopped')
  expect(runLine(job({ status: 'done_with_errors', errors: 2 }), null)).toEqual({ text: '2 batches failed', tone: 'crimson', logs: true })
  expect(runLine(job({ status: 'failed', errors: 1 }), null)?.text).toBe('1 batch failed')
  expect(runLine(job({ status: 'failed' }), null)).toEqual({ text: 'Failed', tone: 'crimson', logs: true })
  expect(runLine(job({ status: 'done_with_errors' }), null)).toBeNull()
  expect(runLine(job({ status: 'done' }), job({ status: 'running', chunks_done: 2, chunks_total: 6, summary: { step: { kind: 'batches', runner: 'hy', count: null } } }))?.text).toBe('Auditing terms · Batch 2 of 6 · hy')
  expect(runLine(job({ status: 'done' }), null)).toBeNull()
  expect(runLine(null, null)).toBeNull()
})

test('an audit line leaves out the batch while none is counted, and falls back to the job runner', () => {
  expect(runLine(null, audit({ status: 'queued', runner: { name: 'hy' } }))?.text).toBe('Auditing terms · hy')
  expect(runLine(null, audit({ status: 'queued' }))?.text).toBe('Auditing terms')
})

test('a finished audit says nothing', () => {
  expect(runLine(null, audit({ status: 'done', chunks_total: 6, chunks_done: 6 }))).toBeNull()
})

test.each([
  [{ status: 'queued' }, true],
  [{ status: 'running' }, true],
  [{ status: 'paused' }, true],
  [{ status: 'cancelled' }, true],
  [{ status: 'cancelled', finished_at: '2026-10-26T00:00:05Z' }, false],
  [{ status: 'done', finished_at: '2026-10-26T00:00:05Z' }, false],
  [{ status: 'failed' }, false],
])('%o is live: %s', (over, live) => {
  expect(isLive(job(over))).toBe(live)
})

test('no job is not live', () => {
  expect(isLive(null)).toBe(false)
})
