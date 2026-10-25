import { describe, expect, it } from 'vitest'
import { exactTime, relativeTime } from './relativeTime'

describe('relativeTime', () => {
  it('formats past and recent times', () => {
    const now = Date.now()
    const twoDaysAgo = new Date(now - 2 * 86_400 * 1000).toISOString()
    const twoHoursAgo = new Date(now - 2 * 3_600 * 1000).toISOString()
    const fiveMinutesAgo = new Date(now - 5 * 60 * 1000).toISOString()
    const tenSecondsAgo = new Date(now - 10 * 1000).toISOString()

    expect(relativeTime(twoDaysAgo)).toBe('2 days ago')
    expect(relativeTime(twoHoursAgo)).toBe('2 hours ago')
    expect(relativeTime(fiveMinutesAgo)).toBe('5 minutes ago')
    expect(relativeTime(tenSecondsAgo)).toBe('just now')
  })
})

describe('exactTime', () => {
  it('formats an ISO timestamp to medium date and short time in en-US', () => {
    const iso = '2026-10-24T12:00:00Z'
    const formatted = exactTime(iso)

    expect(formatted).toMatch(/Oct 2[45], 2026/)
    expect(formatted).toMatch(/AM|PM/)
    expect(formatted).not.toBe(relativeTime(iso))
  })
})
