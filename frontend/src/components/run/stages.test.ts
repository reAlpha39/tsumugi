import { describe, expect, test } from 'vitest'
import { batchWait, currentStage, STAGES, stageOf } from './stages'
import { job } from '../../test/factories'

describe('stageOf', () => {
  test('stageOf("autofix") is coloured like Draft and never ochre, which belongs to Needs you', () => {
    const autofix = stageOf('autofix')
    const draft = stageOf('draft')
    expect(autofix.label).toBe('Auto-fix')
    expect(autofix.text).toBe(draft.text)
    expect(autofix.bar).toBe(draft.bar)
    expect(`${autofix.text} ${autofix.bar}`).not.toMatch(/ochre/)
  })

  test('stageOf("draft") returns the Draft label and indigo styling', () => {
    expect(stageOf('draft')).toEqual({
      label: 'Draft',
      text: 'text-indigo',
      bar: 'border-indigo',
    })
  })

  test('stageOf("review") returns the Review label and indigo styling', () => {
    expect(stageOf('review')).toEqual({
      label: 'Review',
      text: 'text-indigo',
      bar: 'border-indigo',
    })
    expect(STAGES.review).toEqual({
      label: 'Review',
      text: 'text-indigo',
      bar: 'border-indigo',
    })
  })

  test('stageOf("fluency") returns the Fluency label and indigo styling, like Review', () => {
    expect(stageOf('fluency')).toEqual({
      label: 'Fluency',
      text: 'text-indigo',
      bar: 'border-indigo',
    })
    expect(STAGES.fluency).toEqual({
      label: 'Fluency',
      text: 'text-indigo',
      bar: 'border-indigo',
    })
  })

  test('stageOf("escalate") returns the Escalate label and indigo styling, never ochre', () => {
    const expected = { label: 'Escalate', text: 'text-indigo', bar: 'border-indigo' }
    expect(stageOf('escalate')).toEqual(expected)
    expect(STAGES.escalate).toEqual(expected)
    // Ochre is the Needs you colour: no stage borrows it.
    expect(`${stageOf('escalate').text} ${stageOf('escalate').bar}`).not.toContain('ochre')
  })

  test('stageOf("qc") returns the QC label and moss styling', () => {
    expect(stageOf('qc')).toEqual({
      label: 'QC',
      text: 'text-moss',
      bar: 'border-moss',
    })
  })

  test('unknown stage falls back with capitalized label', () => {
    expect(stageOf('unknown')).toEqual({
      label: 'Unknown',
      text: 'text-muted',
      bar: 'border-rule',
    })
  })
})

describe('currentStage', () => {
  test('returns null for null job or empty stages', () => {
    expect(currentStage(null)).toBeNull()
    expect(currentStage(job({ stages: [] }))).toBeNull()
  })

  test('returns the stage marked current', () => {
    const j = job({
      stages: [
        { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
        { key: 'review', label: 'Review', state: 'current', done: 3, total: 10 },
        { key: 'qc', label: 'QC', state: 'waiting', done: 0, total: null },
      ],
    })
    expect(currentStage(j)).toEqual({
      key: 'review',
      label: 'Review',
      state: 'current',
      done: 3,
      total: 10,
    })
  })

  test('returns null when no stage is current', () => {
    const j = job({
      stages: [
        { key: 'draft', label: 'Draft', state: 'done', done: 10, total: 10 },
        { key: 'review', label: 'Review', state: 'done', done: 10, total: 10 },
      ],
    })
    expect(currentStage(j)).toBeNull()
  })
})

describe('batchWait', () => {
  const draftStages = [{ key: 'draft' as const, label: 'Draft', state: 'current' as const, done: 0, total: 980 }]
  const row = (over: Record<string, unknown> = {}) => ({ id: 'b1', chunks: [0, 9], status: 'in_progress', done: 412, total: 980, ...over })
  const waiting = (batch: unknown, over: Parameters<typeof job>[0] = {}) =>
    job({ status: 'running', stages: draftStages, summary: { stage: 'draft', batch }, ...over })

  test('returns null when summary.batch is missing or malformed', () => {
    expect(batchWait(job({ stages: draftStages }))).toBeNull()
    expect(batchWait(waiting('nope'))).toBeNull()
    expect(batchWait(waiting([null, 3, { id: 'x' }]))).toBeNull()
    expect(batchWait(null)).toBeNull()
  })

  test('returns null when every batch is terminal', () => {
    expect(batchWait(waiting([row({ status: 'completed' }), row({ status: 'failed' }), row({ status: 'expired' })]))).toBeNull()
  })

  test('returns null when the current stage is not draft', () => {
    const review = [{ key: 'review' as const, label: 'Review', state: 'current' as const, done: 1, total: 2 }]
    expect(batchWait(waiting([row()], { stages: review }))).toBeNull()
  })

  test('returns null for a cancelled job that still has an in_progress batch row', () => {
    expect(batchWait(waiting([row()], { status: 'cancelled' }))).toBeNull()
    expect(batchWait(waiting([row()], { status: 'failed' }))).toBeNull()
  })

  test('sums progress over several unfinished batches only', () => {
    const rows = [row({ done: 100, total: 300 }), row({ status: 'validating', done: 12, total: 680 }), row({ status: 'completed', done: 50, total: 50 })]
    expect(batchWait(waiting(rows))).toEqual({ done: 112, total: 980 })
    expect(batchWait(waiting([row()], { status: 'paused' }))).toEqual({ done: 412, total: 980 })
  })

  test('has no count when an unfinished batch reports none', () => {
    expect(batchWait(waiting([row(), row({ done: null, total: null })]))).toEqual({ done: null, total: null })
  })
})
