import type { JSX, MouseEvent } from 'react'
import { flushSync } from 'react-dom'
import type { Step } from './routesDraft'

const STEPS = [{ step: -1, label: 'Up' }, { step: 1, label: 'Down' }] as const

/** Up and Down for one item of a list, at `index` of `count`. */
export function StepButtons({ name, index, count, onStep, className }: {
  name: string
  index: number
  count: number
  onStep: (step: Step) => void
  className: string
}): JSX.Element {
  const isAtEnd = (step: Step) => index + step < 0 || index + step >= count
  const move = (event: MouseEvent<HTMLButtonElement>, step: Step) => {
    if (isAtEnd(step)) return
    const button = event.currentTarget
    flushSync(() => onStep(step))
    button.scrollIntoView?.({ block: 'nearest' }) // the item moved, so follow it: the focus is still on its button
  }
  return (
    <span className="flex shrink-0 gap-1">
      {STEPS.map(({ step, label }) => (
        <button
          key={label}
          type="button"
          aria-label={`Move ${name} ${label.toLowerCase()}`}
          aria-disabled={isAtEnd(step) || undefined} // not `disabled`: that would drop the keyboard focus at the end
          onClick={(event) => move(event, step)}
          className={className}
        >
          {label}
        </button>
      ))}
    </span>
  )
}
