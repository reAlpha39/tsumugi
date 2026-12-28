import type { JSX, MouseEvent } from 'react'
import { flushSync } from 'react-dom'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { quietButton } from '../common/buttons'

const STEPS = [{ step: -1, label: 'up', Icon: ArrowUp }, { step: 1, label: 'down', Icon: ArrowDown }]

/** Up and down for one item of a list, at `index` of `count`. `onMove` gets the item's new place. */
export function StepButtons({ name, index, count, onMove }: {
  name: string
  index: number
  count: number
  onMove: (to: number) => void
}): JSX.Element {
  const isOutside = (to: number) => to < 0 || to >= count
  const move = (event: MouseEvent<HTMLButtonElement>, to: number) => {
    if (isOutside(to)) return
    const button = event.currentTarget
    flushSync(() => onMove(to))
    button.scrollIntoView?.({ block: 'nearest' }) // the item moved, so follow it: the focus is still on its button
  }
  return (
    <span className="flex shrink-0">
      {STEPS.map(({ step, label, Icon }) => (
        <button
          key={label}
          type="button"
          aria-label={`Move ${name} ${label}`}
          title={`Move ${label}`}
          aria-disabled={isOutside(index + step) || undefined} // not `disabled`: that would drop the keyboard focus at the end
          onClick={(event) => move(event, index + step)}
          className={`${quietButton} w-6 px-0! max-[720px]:w-9`}
        >
          <Icon size={16} aria-hidden="true" />
        </button>
      ))}
    </span>
  )
}
