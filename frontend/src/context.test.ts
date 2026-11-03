import { describe, expect, it } from 'vitest'
import { extractsByJob } from './context'

describe('extractsByJob', () => {
  it('is true for the engines whose scripts come from an extraction job', () => {
    expect(extractsByJob('bgi')).toBe(true)
    expect(extractsByJob('yuris')).toBe(true)
    expect(extractsByJob('siglus')).toBe(true)
  })

  it('is false for kirikiri and an engine it does not know', () => {
    expect(extractsByJob('kirikiri')).toBe(false)
    expect(extractsByJob('')).toBe(false)
  })
})
