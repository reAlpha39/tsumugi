import { compact, formatElapsed, formatTime } from './figures'
import { localIso } from '../../test/clock'

describe('figures', () => {
  test('compact formats numbers with k and M suffix', () => {
    expect(compact(999)).toBe('999')
    expect(compact(1500)).toBe('1.5k')
    expect(compact(1000)).toBe('1k')
    expect(compact(1_200_000)).toBe('1.2M')
  })

  test('formatElapsed formats milliseconds into human-readable elapsed time', () => {
    expect(formatElapsed(0)).toBe('0 s')
    expect(formatElapsed(25_000)).toBe('25 s')
    expect(formatElapsed(59_999)).toBe('59 s')
    expect(formatElapsed(60_000)).toBe('1 min 0 s')
    expect(formatElapsed(65_000)).toBe('1 min 5 s')
    expect(formatElapsed(3_599_000)).toBe('59 min 59 s')
    expect(formatElapsed(5_040_000)).toBe('1 h 24 min')
    expect(formatElapsed(-5)).toBe('0 s')
  })

  test('formatTime formats ISO datetime to HH:mm:ss', () => {
    expect(formatTime(localIso(9, 22, 6, 5, 9))).toBe('06:05:09')
  })
})
