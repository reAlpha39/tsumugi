import { vi } from 'vitest'

export function freezeNow(at: Date = new Date(2026, 9, 26, 9, 0)): void {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(at)
}

export function localIso(month: number, day: number, hour = 0, minute = 0, second = 0): string {
  return new Date(2026, month, day, hour, minute, second).toISOString()
}
