import { useState, type DragEvent, type JSX } from 'react'
import { GripVertical } from 'lucide-react'
import type { FileOut } from '../../types'
import { linesText, scriptBoxId, scriptsText } from './routeText'
import { StepButtons } from './StepButtons'

/** The scripts of a route in reading order, or those in no route. */
export function RouteScripts({ scripts, names, ticked, onTick, onMove }: {
  scripts: FileOut[]
  names: Map<number, string>
  ticked: ReadonlySet<number>
  /** Left out when there is nowhere to move a script to: then none can be ticked. */
  onTick?: (ticked: ReadonlySet<number>) => void
  /** Gets a script and its new place. Left out for scripts that stand in name order. */
  onMove?: (id: number, to: number) => void
}): JSX.Element {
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
  return (
    <div>
      {onTick && scripts.length > 0 && (
        <label className="flex w-fit items-center gap-2 py-2">
          <input
            type="checkbox"
            aria-label={`Select all ${scriptsText(scripts.length)}`}
            className="accent-indigo-solid"
            checked={count === scripts.length}
            ref={(box) => { if (box) box.indeterminate = count > 0 && count < scripts.length }}
            onChange={() => onTick(new Set(count === scripts.length ? [] : scripts.map((script) => script.id)))}
          />
          {scriptsText(scripts.length)}
        </label>
      )}
      <ol
        className="-mb-4 pb-4" // the room below the last script is the end of the list, not outside it
        onDragOver={(event) => { if (event.target === event.currentTarget) over(event, scripts.length - 1) }}
        onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setGap(null) }}
        onDrop={drop}
        onDragEnd={endDrag}
      >
        {scripts.map((script, index) => {
          const name = names.get(script.id) ?? script.relative_path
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
              className={`relative flex min-h-10 items-center gap-x-2 border-t border-rule py-1 ${dragged === index ? 'opacity-50' : ''}`}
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
              <span className="shrink-0 text-right text-meta text-muted tabular-nums" style={{ minWidth: `${String(scripts.length).length}ch` }}>
                {index + 1}
              </span>
              {/* In the narrow panel the lines stand under the name, which needs the width. */}
              <div className="flex min-w-0 flex-1 flex-col @min-[620px]:flex-row @min-[620px]:items-center @min-[620px]:gap-2">
                <label htmlFor={onTick && scriptBoxId(script.id)} className="flex-1 wrap-anywhere">{name}</label>
                <span className="shrink-0 text-meta text-muted">{linesText(script.lines)}</span>
              </div>
              {onMove && (
                <>
                  <StepButtons name={name} index={index} count={scripts.length} onMove={(to) => onMove(script.id, to)} />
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
