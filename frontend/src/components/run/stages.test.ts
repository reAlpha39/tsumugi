import { describe, expect, test } from 'vitest'
import { batchWait, currentStage, fallbackCounts, STAGES, stageCount, stageOf, stageText } from './stages'
import { job } from '../../test/factories'

describe('stageOf', () => {
  test('the re-review check reads as Verify, not its code key', () => {
    expect(stageOf('rereview_check').label).toBe('Verify')
  })

  test('Read-through has the label and colours of Re-review', () => {
    expect(stageOf('route_review')).toEqual({ ...stageOf('rereview'), label: 'Read-through' })
  })

  test('a copy of a repeated scene is named for what it is', () => {
    expect(stageOf('tm')).toEqual({ label: 'Repeated scene', text: 'text-indigo', bar: 'border-indigo' })
  })

  test('an unknown key with an underscore reads as words', () => {
    expect(stageOf('some_stage').label).toBe('Some stage')
  })

  test('stageOf("autofix") is coloured like Draft and never ochre, which belongs to Triage', () => {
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
    // Ochre is the Triage colour: no stage borrows it.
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

  test('counts an open batch during Review and Fluency', () => {
    for (const key of ['review', 'fluency'] as const) {
      const stages = [{ key, label: key, state: 'current' as const, done: 0, total: 980 }]
      expect(batchWait(waiting([row()], { stages, summary: { stage: key, batch: [row()] } }))).toEqual({ done: 412, total: 980 })
    }
  })

  test.each(['rereview', 'route_review'] as const)('batchWait returns null during %s', (key) => {
    const stages = [{ key, label: key, state: 'current' as const, done: 0, total: 5 }]
    expect(batchWait(waiting([row()], { stages }))).toBeNull()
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

describe('stageCount and stageText', () => {
  const stage = (over: Record<string, unknown>) => ({ key: 'review', label: 'Review', state: 'current', done: 4, total: 10, ...over }) as never

  test('stageCount reads "done of total", with QC and Re-review worded their own way', () => {
    expect(stageCount(stage({}))).toBe('4 of 10')
    expect(stageCount(stage({ key: 'qc', label: 'QC', done: 3152, total: 5000 }))).toBe('3,152 checked')
    expect(stageCount(stage({ key: 'rereview', label: 'Re-review', done: null, total: 3152 }))).toBe('3,152 lines') // a run from before its count
    expect(stageCount(stage({ key: 'rereview', label: 'Re-review', done: 12, total: 77 }))).toBe('12 of 77')
  })

  test('stageCount is null when the stage does not know its total', () => {
    expect(stageCount(stage({ key: 'fluency', label: 'Fluency', total: null }))).toBeNull()
  })

  test('stageCount gives the batch wait for a current Draft with one', () => {
    const draft = stage({ key: 'draft', label: 'Draft' })
    expect(stageCount(draft, { done: 412, total: 980 })).toBe('waiting for batch, 412 of 980')
    expect(stageCount(stage({ key: 'draft', label: 'Draft', state: 'done' }), { done: 1, total: 2 })).toBe('4 of 10')
  })

  test('stageText words a current Review or Fluency batch wait like Draft', () => {
    expect(stageText(stage({ key: 'fluency', label: 'Fluency' }), { done: 5, total: 9 })).toBe('Fluency · waiting for batch, 5 of 9')
    expect(stageText(stage({ key: 'review', label: 'Review' }), { done: 5, total: 9 })).toBe('Review · waiting for batch, 5 of 9')
  })

  test('stageText joins the label and the count', () => {
    expect(stageText(stage({}))).toBe('Review 4 of 10')
    expect(stageText(stage({ key: 'qc', label: 'QC', done: 3152 }))).toBe('QC 3,152 checked')
    expect(stageText(stage({ key: 'fluency', label: 'Fluency', total: null }))).toBe('Fluency')
    expect(stageText(stage({ key: 'draft', label: 'Draft' }), { done: 412, total: 980 })).toBe('Draft · waiting for batch, 412 of 980')
  })
})

test('fallbackCounts reads the quota count, 0 for a run from before it', () => {
  expect(fallbackCounts(job({ summary: { fallback: { answered: 9, blocked: 1, failed: 2, quota: 6 } } }))).toEqual({ answered: 9, blocked: 1, failed: 2, quota: 6 })
  expect(fallbackCounts(job({ summary: { fallback: { answered: 3, blocked: 1, failed: 2 } } }))).toEqual({ answered: 3, blocked: 1, failed: 2, quota: 0 })
  expect(fallbackCounts(job({ summary: {} }))).toBeNull()
})
