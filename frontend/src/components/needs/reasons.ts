export type ReasonTone = 'ochre' | 'crimson' | 'neutral'

export const REASON_BAR: Record<ReasonTone, string> = {
  ochre: 'border-ochre bg-need-why',
  crimson: 'border-crimson bg-bad-why',
  neutral: 'border-rule bg-why',
}

export function reasonTone(label: string): ReasonTone {
  if (
    label === 'Flag' ||
    label === 'Sent back' ||
    label === 'Japanese left' ||
    label === 'Punctuation' ||
    label === 'Missing symbol' ||
    label === 'Too long for box' ||
    label === 'Glossary'
  ) {
    return 'ochre'
  }
  if (label === 'Orphaned') return 'neutral'
  return 'crimson'
}
