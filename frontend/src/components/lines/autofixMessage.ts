import type { LineOut } from '../../types'

/** What a `kept` auto-fix says: the backend's own note, or a plain line when it sent none. It names the line, which may not be the open one by then. */
export const autofixKeptMessage = (line: LineOut, note: string | null): string => {
  const text = note?.trim()
  return `Line ${line.ordinal}: ${text ? `Auto-fix: ${text}` : 'Auto-fix kept the old text.'}`
}
