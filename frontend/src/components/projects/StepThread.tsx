import { Check } from 'lucide-react'
import type { JSX, ReactNode, Ref } from 'react'

export type StepState = 'future' | 'active' | 'done' | 'failed'

const STATE_WORD: Record<StepState, string> = {
  future: 'Not started',
  active: 'Current step',
  done: 'Done',
  failed: 'Failed',
}

const KNOT: Record<StepState, string> = {
  future: 'border-2 border-step bg-paper text-muted',
  active: 'border-2 border-indigo-solid bg-indigo-solid text-white',
  done: 'border-2 border-moss bg-moss text-surface',
  failed: 'border-2 border-crimson bg-surface text-crimson',
}

/** The new-project steps as one ordered list: a knot per step and a line down the left that turns moss once the step above it is done. */
export function StepThread({ steps }: { steps: { title: string; state: StepState; children: ReactNode; headingRef?: Ref<HTMLHeadingElement> }[] }): JSX.Element {
  return (
    <ol role="list">
      {steps.map(({ title, state, children, headingRef }, i) => (
        <li key={title} className="relative grid grid-cols-[28px_minmax(0,1fr)] gap-x-4 pb-6 last:pb-0">
          <span className="sr-only">{STATE_WORD[state]}</span>
          <span
            aria-hidden="true"
            className={`relative z-10 flex h-7 w-7 items-center justify-center rounded-full text-meta font-semibold ${KNOT[state]}`}
          >
            {state === 'done' ? <Check size={14} strokeWidth={3} /> : state === 'failed' ? '!' : i + 1}
          </span>
          <div className="flex min-h-7 items-center">
            <h2
              ref={headingRef}
              tabIndex={-1}
              className={`outline-none ${state === 'future' ? 'text-pane font-medium text-muted' : 'text-pane font-semibold'}`}
            >{title}</h2>
          </div>
          <div className="col-start-2 mt-2 min-w-0">{children}</div>
          {i < steps.length - 1 && (
            <span aria-hidden="true" className="absolute bottom-0 left-[13px] top-7 w-0.5 bg-rule">
              <span
                className={`block w-full bg-moss transition-[height] duration-500 motion-reduce:transition-none ${state === 'done' ? 'h-full' : 'h-0'}`}
              />
            </span>
          )}
        </li>
      ))}
    </ol>
  )
}
