import { useId, useRef, useState, type JSX } from 'react'
import { flushSync } from 'react-dom'
import { secondaryButton } from '../common/buttons'
import { LineLink } from '../common/LineLink'
import { SELECT } from '../common/controls'
import { routeLabel } from './routeText'
import { above, nearest, setReadFirst, storyOrder, type DraftRoute, type Reason } from './routesDraft'

/** The routes read before this one, with the line that says so where Link routes found it.
 *  Those that come along with a listed one are left out: the chart shows them. */
export function ReadBefore({ slug, route, draft, others, reasons = [], onChange, className }: {
  slug: string
  route: DraftRoute
  draft: DraftRoute[]
  /** The routes that can be read before this one. */
  others: DraftRoute[]
  reasons?: Reason[]
  onChange: (draft: DraftRoute[]) => void
  className: string
}): JSX.Element {
  const id = useId()
  const ref = useRef<HTMLDivElement>(null)
  const [picked, setPicked] = useState('')
  const listed = new Set(nearest(draft, route.key))
  const earlier = above(draft, route.key)
  const free = others.filter((other) => !earlier.has(other.key))
  const target = free.find((other) => String(other.key) === picked)
  const name = route.name.trim() || 'this route'

  // One line may prove several routes: they share a box.
  const boxes = new Map<string, { routes: DraftRoute[]; reason?: Reason }>()
  for (const other of storyOrder(draft).filter(({ key }) => listed.has(key))) {
    const reason = reasons.find((r) => r.key === route.key && r.other === other.key)
    const box = reason ? `${reason.line_id} ${reason.why}` : `route ${other.key}`
    boxes.set(box, { routes: [...(boxes.get(box)?.routes ?? []), other], reason })
  }

  const removeButtons = () => [...ref.current!.querySelectorAll<HTMLElement>('li button')]
  const picker = () => ref.current!.querySelector('select')

  const add = () => {
    if (!target) return
    flushSync(() => {
      onChange(setReadFirst(draft, route.key, target.key, true))
      setPicked('')
    })
    ;(picker() ?? removeButtons().at(-1))?.focus() // the picker goes with the last route it offered
  }

  const remove = (key: number, button: HTMLElement) => {
    const at = removeButtons().indexOf(button)
    flushSync(() => onChange(setReadFirst(draft, route.key, key, false)))
    const left = removeButtons()
    ;(left[at] ?? left.at(-1) ?? picker())?.focus()
  }

  return (
    <div ref={ref} role="group" aria-labelledby={id} className={`px-4 pt-3 pb-3.5 ${className}`}>
      <h3 id={id} className="font-semibold wrap-anywhere">{`Read before ${name}`}</h3>
      {boxes.size > 0 && (
        <ul className="mt-2 flex flex-col gap-2">
          {[...boxes].map(([box, { routes, reason }]) => (
            // The look of the route's card in the chart.
            <li key={box} className={`rounded-card border border-rule bg-paper pr-1.5 pl-3 ${reason ? 'py-1.5' : 'py-[3px]'}`}>
              {routes.map((other) => (
                <div key={other.key} className="flex min-h-[26px] items-center gap-2">
                  <span className="min-w-0 flex-1 font-semibold wrap-anywhere">{routeLabel(other)}</span>
                  <button
                    type="button"
                    aria-label={`Remove ${routeLabel(other)}`}
                    className="rounded-control px-2 py-[5px] text-meta text-muted hover:bg-surface hover:text-ink touch:py-2.5"
                    onClick={(event) => remove(other.key, event.currentTarget)}
                  >
                    Remove
                  </button>
                </div>
              ))}
              {reason && (
                <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2.5 gap-y-1 pt-0.5 pr-1.5 pb-1.5 wrap-anywhere">
                  <dt className="text-meta/5 text-muted">Why</dt>
                  <dd>{reason.why}</dd>
                  <dt className="text-meta/5 text-muted">Proof</dt>
                  <dd><span lang="ja">{reason.quote}</span> <LineLink slug={slug} id={reason.line_id} newTab>Open line</LineLink></dd>
                </dl>
              )}
            </li>
          ))}
        </ul>
      )}
      {free.length > 0 && (
        <div className="mt-2 flex items-center gap-2">
          <select aria-label={`Route to read before ${name}`} className={`${SELECT} min-w-0 flex-1`} value={target ? picked : ''} onChange={(e) => setPicked(e.target.value)}>
            <option value="">Choose a route</option>
            {free.map((other) => <option key={other.key} value={other.key}>{routeLabel(other)}</option>)}
          </select>
          <button type="button" aria-disabled={!target || undefined} className={secondaryButton} onClick={add}>Add</button>
        </div>
      )}
    </div>
  )
}
