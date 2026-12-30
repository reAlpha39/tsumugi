import type { JSX } from 'react'

const WIDTHS = ['w-3/5', 'w-4/5', 'w-2/5', 'w-3/4', 'w-1/2'] // uneven, like the text they stand for

/** Grey bars where text will stand. They take their room at once but show only when the wait is long (`shown-late`). */
export function WaitBars({ rows, className = '' }: { rows: number; className?: string }): JSX.Element {
  return (
    <div aria-hidden="true" className={`shown-late flex max-w-xl flex-col gap-3.5 ${className}`}>
      {Array.from({ length: rows }, (_, i) => (
        <span key={i} className={`h-2.5 rounded-full bg-rule ${WIDTHS[i % WIDTHS.length]}`} />
      ))}
    </div>
  )
}
