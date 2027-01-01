import { describe, expect, it } from 'vitest'
import { REASON_BAR, reasonTone } from './reasons'

describe('reasonTone', () => {
  it('maps Flag to ochre', () => {
    expect(reasonTone('Flag')).toBe('ochre')
  })

  it('maps Sent back to ochre', () => {
    expect(reasonTone('Sent back')).toBe('ochre')
  })

  it('maps Japanese left to ochre', () => {
    expect(reasonTone('Japanese left')).toBe('ochre')
  })

  it('maps Punctuation to ochre', () => {
    expect(reasonTone('Punctuation')).toBe('ochre')
  })

  it('maps Missing symbol to ochre', () => {
    expect(reasonTone('Missing symbol')).toBe('ochre')
  })

  it('maps Too long for box to ochre', () => {
    expect(reasonTone('Too long for box')).toBe('ochre')
  })

  it('maps Glossary to ochre', () => {
    expect(reasonTone('Glossary')).toBe('ochre')
  })

  it('maps Orphaned to neutral', () => {
    expect(reasonTone('Orphaned')).toBe('neutral')
  })

  it('maps Missing voice tag to crimson', () => {
    expect(reasonTone('Missing voice tag')).toBe('crimson')
  })

  it('maps Invalid reply to crimson', () => {
    expect(reasonTone('Invalid reply')).toBe('crimson')
  })
})

describe('REASON_BAR', () => {
  it('maps ochre to border-ochre bg-need-why', () => {
    expect(REASON_BAR.ochre).toBe('border-ochre bg-need-why')
  })

  it('maps crimson to border-crimson bg-bad-why', () => {
    expect(REASON_BAR.crimson).toBe('border-crimson bg-bad-why')
  })

  it('maps neutral to border-rule bg-why', () => {
    expect(REASON_BAR.neutral).toBe('border-rule bg-why')
  })
})

