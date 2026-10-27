import { describe, expect, test } from 'vitest'
import { stageOf } from './stages'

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
