import type { JSX } from 'react'
import type { Sum } from './figures'

/** Done, then drafted and Triage together; the ground is what is not translated. The figures stand beside it. */
export function LinesBar({ sum, className = '' }: { sum: Sum; className?: string }): JSX.Element {
  const width = (lines: number) => `${sum.lines ? (lines / sum.lines) * 100 : 0}%`
  return (
    <span aria-hidden="true" className={`flex h-[3px] w-full overflow-hidden rounded-sm bg-rule ${className}`}>
      <span className="bg-moss" style={{ width: width(sum.done) }} />
      <span className="bg-indigo-line" style={{ width: width(sum.drafted + sum.triage) }} />
    </span>
  )
}
