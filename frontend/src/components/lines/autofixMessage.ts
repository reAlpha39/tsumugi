/** What a `kept` auto-fix says: the backend's own note, or a plain line when it sent none. */
export const autofixKeptMessage = (note: string | null): string => {
  const text = note?.trim()
  return text ? `Auto-fix: ${text}` : 'Auto-fix kept the old text.'
}

/** What an auto-fix says besides the new text: the old text was kept, or the call failed. */
export interface AutofixNote {
  kind: 'kept' | 'failed'
  text: string
}
