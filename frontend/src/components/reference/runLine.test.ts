import type { PrepareJob } from '../../types'
import { failText, isLive, stepRow } from './runLine'

const job = (over: Partial<PrepareJob> = {}): PrepareJob => ({
  id: 1, status: 'done', chunks_done: 0, chunks_total: 0, started_at: null, finished_at: null, summary: {}, errors: 0, error: null, ...over,
})

test.each([
  [{ kind: 'naming' }, ['Step', 'Naming speakers']],
  [{ kind: 'batches' }, ['Batch', '3 of 1,200']],
  [{ kind: 'judge_terms', count: 1 }, ['Step', 'Judging 1 term']],
  [{ kind: 'judge_terms', count: 5 }, ['Step', 'Judging 5 terms']],
  [{ kind: 'judge_terms' }, ['Step', 'Judging terms']],
  [{ kind: 'judge_styles', count: 1 }, ['Step', 'Judging 1 speaking style']],
  [{ kind: 'judge_styles', count: 4 }, ['Step', 'Judging 4 speaking styles']],
  [{ kind: 'judge_styles' }, ['Step', 'Judging speaking styles']],
  [{ kind: 'notes', count: 1 }, ['Step', 'Reading 1 glossary note']],
  [{ kind: 'notes', count: 12 }, ['Step', 'Reading 12 glossary notes']],
  [{ kind: 'notes' }, ['Step', 'Reading glossary notes']],
])('the step row of %o is %o', (step, row) => {
  expect(stepRow(job({ status: 'running', chunks_done: 3, chunks_total: 1200, summary: { step: { runner: 'neon', count: null, ...step } as never } }))).toEqual(row)
})

test('without a step the row is the batch when batches are counted, else Starting', () => {
  expect(stepRow(job({ status: 'queued' }))).toEqual(['Step', 'Starting'])
  expect(stepRow(job({ status: 'running', chunks_done: 2, chunks_total: 6 }))).toEqual(['Batch', '2 of 6'])
})

test.each([
  [{ status: 'failed', error: 'The runner said no', errors: 1 }, 'The runner said no'],
  [{ status: 'failed' }, 'Failed'],
  [{ status: 'done_with_errors', errors: 2 }, '2 batches failed'],
  [{ status: 'done_with_errors', errors: 1 }, '1 batch failed'],
  [{ status: 'done_with_errors' }, null],
  [{ status: 'done', errors: 1 }, null],
  [{ status: 'cancelled' }, null],
])('the failure of %o is %s', (over, text) => {
  expect(failText(job(over))).toBe(text)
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
