export type ReasonTone = 'ochre' | 'crimson' | 'neutral'

export function reasonTone(label: string): ReasonTone {
  if (label === 'Flag') return 'ochre'
  if (label === 'Orphaned') return 'neutral'
  return 'crimson'
}
