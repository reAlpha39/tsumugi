import { useId, useMemo, useState, type JSX, type Ref } from 'react'
import { flushSync } from 'react-dom'
import type { FileOut } from '../../types'
import { secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { SELECT } from '../common/controls'
import { ScrollRegion } from '../common/ScrollRegion'
import { ConfirmDelete } from '../reference/ConfirmDelete'
import { control, fieldLabel } from '../settings/fieldStyles'
import { ReadBefore } from './ReadBefore'
import { RouteScripts } from './RouteScripts'
import { NOT_IN_A_ROUTE, routeLabel, scriptBoxId, scriptNames, scriptsText } from './routeText'
import { above, moveScript, moveScripts, renameRoute, unrouted, type DraftRoute, type Reason } from './routesDraft'

export interface RouteEditorProps {
  slug: string
  draft: DraftRoute[]
  files: FileOut[]
  /** The key of the route being edited; null shows the scripts in no route. */
  selected: number | null
  ticked: ReadonlySet<number>
  onChange: (draft: DraftRoute[]) => void
  onTick: (ticked: ReadonlySet<number>) => void
  onDelete: () => void
  /** What Link routes added, and the line that says so. */
  reasons?: Reason[]
  /** The last script was moved away, so nothing here can take the focus. */
  onEmptied: () => void
  nameRef?: Ref<HTMLInputElement>
  /** A fixed width; without it the editor takes what there is. */
  width?: number
  isLocked: boolean
}

const NOWHERE = 'none' // the value of "Not in a route"; empty is no choice yet

/** One route and its scripts, or the scripts in no route. Every change goes to `onChange`; nothing is saved here. */
export function RouteEditor({ slug, draft, files, selected, ticked, onChange, onTick, onDelete, reasons, onEmptied, nameRef, width, isLocked }: RouteEditorProps): JSX.Element {
  const id = useId()
  const route = draft.find((r) => r.key === selected)
  const names = useMemo(() => scriptNames(files), [files])
  const byId = useMemo(() => new Map(files.map((file) => [file.id, file])), [files])
  const scripts = route ? route.scripts.flatMap((fileId) => byId.get(fileId) ?? []) : unrouted(draft, files)
  const others = route ? draft.filter((other) => other !== route && !above(draft, other.key).has(route.key)) : [] // no circle

  const targets = [
    ...draft.filter((r) => r !== route).map((r) => ({ value: String(r.key), label: routeLabel(r) })),
    ...(route ? [{ value: NOWHERE, label: NOT_IN_A_ROUTE }] : []),
  ]
  const [picked, setPicked] = useState('') // stays after a move: the next scripts often go to the same route
  const target = targets.some((t) => t.value === picked) ? picked : ''
  const moving = scripts.filter((script) => ticked.has(script.id)).map((script) => script.id)

  const move = () => {
    if (!target) return
    // The focus goes to the script that takes the place of the moved ones, so sorting goes on from there.
    const next = scripts[scripts.findLastIndex((script) => ticked.has(script.id)) + 1]
      ?? scripts.findLast((script) => !ticked.has(script.id))
    flushSync(() => {
      onChange(moveScripts(draft, moving, target === NOWHERE ? null : Number(target)))
      onTick(new Set())
    })
    if (next) document.getElementById(scriptBoxId(next.id))?.focus()
    else onEmptied()
  }

  // Under the chart there is room for two columns, each scrolling on its own; on a phone the page's one column scrolls.
  const isSplit = others.length > 0
  return (
    // Clipped, not hidden: a hidden overflow would keep the scripts' heading from sticking to the top of that column.
    <Card
      inert={isLocked}
      className={`@container flex min-h-0 min-w-0 flex-col overflow-clip ${width ? 'shrink-0' : 'flex-1 max-[720px]:flex-none'}`}
      style={{ width }}
    >
      <header className="grid shrink-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-2 gap-y-1.5 border-b border-rule px-4 pt-3 pb-3.5 @min-[620px]:flex @min-[620px]:gap-x-2.5 @min-[620px]:py-2.5">
        {route ? (
          <>
            <label htmlFor={`${id}-name`} className={fieldLabel}>Route name</label>
            <input
              ref={nameRef}
              id={`${id}-name`}
              type="text"
              placeholder="Unnamed"
              className={`${control} col-span-2 row-start-2 w-full text-pane! font-semibold placeholder:font-normal @min-[620px]:w-80`}
              value={route.name}
              onChange={(e) => onChange(renameRoute(draft, route.key, e.target.value))}
            />
            <div className="col-start-2 row-start-1 flex gap-2 @min-[620px]:ml-auto"><ConfirmDelete label="Delete route" onConfirm={onDelete} /></div>
          </>
        ) : <h3 className="text-pane font-semibold">{NOT_IN_A_ROUTE}</h3>}
      </header>
      <ScrollRegion
        label={route ? routeLabel(route) : NOT_IN_A_ROUTE}
        className={`flex-1 scroll-pt-13 max-[720px]:overflow-visible ${isSplit ? '@min-[620px]:grid @min-[620px]:grid-cols-[320px_minmax(0,1fr)] @min-[620px]:grid-rows-[minmax(0,1fr)] min-[720px]:@min-[620px]:overflow-hidden' : ''}`}
      >
        {route && isSplit && (
          <ReadBefore
            slug={slug}
            route={route}
            draft={draft}
            others={others}
            reasons={reasons}
            onChange={onChange}
            className="scroll-thin border-rule @max-[620px]:border-b @min-[620px]:border-r min-[720px]:@min-[620px]:overflow-y-auto"
          />
        )}
        <RouteScripts
          scripts={scripts}
          names={names}
          ticked={ticked}
          onTick={targets.length > 0 ? onTick : undefined}
          onMove={route && ((fileId, to) => onChange(moveScript(draft, route.key, fileId, to)))}
          className={isSplit ? 'scroll-thin scroll-pt-13 min-[720px]:@min-[620px]:overflow-y-auto' : ''}
        >
          <span id={`${id}-move`} role="status" className="shrink-0">{`Move ${scriptsText(moving.length)} to`}</span>
          <select aria-labelledby={`${id}-move`} className={`${SELECT} max-w-60 min-w-0 flex-1`} value={target} onChange={(e) => setPicked(e.target.value)}>
            <option value="">Route</option>
            {targets.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
          <button type="button" aria-disabled={!target || undefined} className={secondaryButton} onClick={move}>Move</button>
        </RouteScripts>
      </ScrollRegion>
    </Card>
  )
}
