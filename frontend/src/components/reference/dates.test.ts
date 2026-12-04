import { shortDate } from './dates'

test('shortDate omits the year only in the current year', () => {
  const now = new Date('2026-12-04T00:00:00Z')
  expect(shortDate('2026-12-02T10:00:00Z', now)).toBe('Dec 2')
  expect(shortDate('2025-11-06T10:00:00Z', now)).toBe('Nov 6, 2025')
})
