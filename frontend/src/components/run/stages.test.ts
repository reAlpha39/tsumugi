import { describe, expect, test } from 'vitest'
import { stageOf } from './stages'

describe('stageOf', () => {
  test('stageOf("autofix") returns the Auto-fix label and ochre styling', () => {
    expect(stageOf('autofix')).toEqual({
      label: 'Auto-fix',
      text: 'text-ochre-ink',
      bar: 'border-ochre',
    })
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
