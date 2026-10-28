import { describe, expect, test } from 'vitest'
import { currentStage, STAGES, stageOf } from './stages'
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
