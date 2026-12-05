import type { JSX } from 'react'

const PILL_TONE = {
  ochre: 'bg-ochre-tint text-ochre-ink',
  crimson: 'bg-crimson-tint text-crimson',
  indigo: 'bg-indigo-tint text-indigo',
  neutral: 'bg-paper text-muted',
} as const

export type PillTone = keyof typeof PILL_TONE

/** A status pill at the right of a Reference list row. */
export function RefPill({ label, tone }: { label: string; tone: PillTone }): JSX.Element {
  return <span className={`shrink-0 whitespace-nowrap rounded-full px-2 text-meta font-medium ${PILL_TONE[tone]}`}>{label}</span>
}
