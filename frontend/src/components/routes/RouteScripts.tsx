import { Fragment, useId, useState, type DragEvent, type JSX, type ReactNode } from 'react'
import { GripVertical } from 'lucide-react'
import type { FileOut } from '../../types'
import { linesText, scriptBoxId, scriptsText, sharedStart } from './routeText'
import { StepButtons } from './StepButtons'

/** A long name breaks between its parts. */
const breakable = (name: string) => name.split(/(?<=[/_])/).map((part, i) => <Fragment key={i}>{i > 0 && <wbr />}{part}</Fragment>)

/** The scripts of a route in reading order, or those in no route. */
export function RouteScripts({ scripts, names, ticked, onTick, onMove, className, children }: {
  scripts: FileOut[]
  names: Map<number, string>
  ticked: ReadonlySet<number>
  /** Left out when there is nowhere to move a script to: then none can be ticked. */
  onTick?: (ticked: ReadonlySet<number>) => void
  /** Gets a script and its new place. Left out for scripts that stand in name order. */
  onMove?: (id: number, to: number) => void
  className: string
  /** Stands in the place of the heading while scripts are ticked. */
  children: ReactNode
}): JSX.Element {
  const allId = useId()
  const count = scripts.filter((script) => ticked.has(script.id)).length
  const [dragged, setDragged] = useState<number | null>(null)
  const [gap, setGap] = useState<number | null>(null) // the dragged script would go before the one at this place
  // The gaps on both sides of the dragged script are where it stands already.
  const isMoving = dragged !== null && gap !== null && gap !== dragged && gap !== dragged + 1
  const over = (event: DragEvent<HTMLElement>, index: number) => {
    if (dragged === null) return
    event.preventDefault() // the browser allows a drop only then
    const { top, height } = event.currentTarget.getBoundingClientRect()
    setGap(event.clientY < top + height / 2 ? index : index + 1)
  }
  const endDrag = () => {
    setDragged(null)
    setGap(null)
  }
  const drop = (event: DragEvent) => {
    if (dragged === null) return
    event.preventDefault()
    if (isMoving) onMove?.(scripts[dragged].id, gap > dragged ? gap - 1 : gap)
    endDrag()
  }
  const toggle = (id: number) => {
    const next = new Set(ticked)
    if (!next.delete(id)) next.add(id)
    onTick?.(next)
  }
  const all = scriptsText(scripts.length)
  const heading = onMove && scripts.length > 1 ? `${all} in reading order` : all
  const shownNames = scripts.map((script) => names.get(script.id) ?? script.relative_path)
  const shared = sharedStart(shownNames)
  if (scripts.length === 0) return <p className={`px-4 py-3.5 text-muted ${className}`}>No scripts</p>
  return (
    <div className={className}>
      <div className="sticky top-0 z-10 flex min-h-[49px] items-center gap-2 border-b border-rule bg-surface px-4 py-2">
        {onTick && (
          <input
            id={allId}
            type="checkbox"
            aria-label={`Select all ${all}`}
            className="shrink-0 accent-indigo-solid"
            checked={count === scripts.length}
            ref={(box) => { if (box) box.indeterminate = count > 0 && count < scripts.length }}
            onChange={() => onTick(new Set(count === scripts.length ? [] : scripts.map((script) => script.id)))}
          />
        )}
        {count > 0 ? children : <h3 className="font-semibold"><label htmlFor={onTick && allId}>{heading}</label></h3>}
      </div>
      <ol
        aria-label={heading}
        className="px-2 pt-1 pb-3" // the room below the last script is the end of the list, not outside it
        onDragOver={(event) => { if (event.target === event.currentTarget) over(event, scripts.length - 1) }}
        onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setGap(null) }}
        onDrop={drop}
        onDragEnd={endDrag}
      >
        {scripts.map((script, index) => {
          const name = shownNames[index]
          return (
            <li
              key={script.id}
              draggable={!!onMove}
              onDragStart={(event) => {
                event.dataTransfer.effectAllowed = 'move'
                event.dataTransfer.setData('application/x-script', '') // not as text: that could be dropped into the name field
                setDragged(index)
              }}
              onDragOver={(event) => over(event, index)}
              className={`group relative flex min-h-8 items-center gap-x-2 rounded-control px-2 py-1 ${ticked.has(script.id) ? 'bg-indigo-tint' : 'hover:bg-paper'} ${dragged === index ? 'opacity-50' : ''}`}
            >
              {isMoving && (gap === index || (gap === scripts.length && index === gap - 1)) && (
                <span data-drop-line aria-hidden="true" className={`absolute inset-x-0 border-t-2 border-indigo ${gap === index ? '-top-px' : '-bottom-px'}`} />
              )}
              {onTick && (
                <input
                  id={scriptBoxId(script.id)}
                  type="checkbox"
                  className="shrink-0 accent-indigo-solid"
                  checked={ticked.has(script.id)}
                  onChange={() => toggle(script.id)}
                />
              )}
              {onMove && (
                <span className="shrink-0 text-right text-meta text-muted tabular-nums" style={{ minWidth: `${String(scripts.length).length}ch` }}>
                  {index + 1}
                </span>
              )}
              <div className="flex min-w-0 flex-1 items-center gap-2 touch:flex-col touch:items-start touch:gap-0">
                <label htmlFor={onTick && scriptBoxId(script.id)} className="min-w-0 flex-1 wrap-anywhere">
                  {shared && <span className="text-muted">{breakable(shared)}</span>}
                  {breakable(name.slice(shared.length))}
                </label>
                <span className={`min-w-14 shrink-0 text-right text-meta text-muted touch:text-left ${onMove ? 'group-hover:opacity-0 group-has-[button:focus-visible]:opacity-0 touch:opacity-100!' : ''}`}>
                  {linesText(script.lines)}
                </span>
              </div>
              {onMove && (
                <>
                  {/* In the place of the lines while the mouse or the focus is here. Never `hidden`: that would take the focus. */}
                  <span className="absolute inset-y-0 right-[30px] flex items-center opacity-0 group-hover:opacity-100 group-has-[button:focus-visible]:opacity-100 touch:static touch:opacity-100">
                    <StepButtons name={name} index={index} count={scripts.length} onMove={(to) => onMove(script.id, to)} />
                  </span>
                  <GripVertical size={14} aria-hidden="true" className="shrink-0 cursor-grab text-muted" />
                </>
              )}
            </li>
          )
        })}
      </ol>
    </div>
  )
}
