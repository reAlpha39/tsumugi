import { describe, expect, it } from 'vitest'
import { reasonTone } from './reasons'

describe('reasonTone', () => {
  it('maps Flag to ochre', () => {
    expect(reasonTone('Flag')).toBe('ochre')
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
