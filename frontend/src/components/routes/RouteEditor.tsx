import { useId, useMemo, useState, type JSX, type Ref } from 'react'
import { flushSync } from 'react-dom'
import type { FileOut } from '../../types'
import { dangerButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { LineLink } from '../common/LineLink'
import { SELECT } from '../common/controls'
import { ScrollRegion } from '../common/ScrollRegion'
import { fieldLabel, input } from '../settings/fieldStyles'
import { RouteScripts } from './RouteScripts'
import { NOT_IN_A_ROUTE, routeLabel, scriptBoxId, scriptNames, scriptsText } from './routeText'
import {
  above, moveScript, moveScripts, nearest, renameRoute, setReadFirst, unrouted, type DraftRoute, type Reason,
} from './routesDraft'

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
  /** What Check reading order added, and the line that says so. */
  reasons?: Reason[]
  /** The last script was moved away, so nothing here can take the focus. */
  onEmptied: () => void
  nameRef?: Ref<HTMLInputElement>
  /** A fixed width; without it the editor takes what there is. */
  width?: number
}

function RouteFields({ slug, route, draft, onChange, reasons = [], nameRef }: Pick<RouteEditorProps, 'slug' | 'draft' | 'onChange' | 'reasons' | 'nameRef'> & { route: DraftRoute }): JSX.Element {
  const id = useId()
  const ticks = nearest(draft, route.key)
  const earlier = above(draft, route.key)
  const shown = reasons.filter(({ key, other }) => key === route.key && route.before.includes(other))
  const lines = [...new Set(shown.map(({ line_id }) => line_id))].map((id) => shown.filter(({ line_id }) => line_id === id)) // one line may prove several
  const others = draft.filter((other) => other !== route && !above(draft, other.key).has(route.key)) // no circle
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-name`} className={fieldLabel}>Name</label>
        <input
          ref={nameRef}
          id={`${id}-name`}
          type="text"
          className={input}
          value={route.name}
          onChange={(e) => onChange(renameRoute(draft, route.key, e.target.value))}
        />
      </div>
      {others.length > 0 && (
        <div role="group" aria-labelledby={`${id}-first`} className="flex flex-col gap-1">
          <span id={`${id}-first`} className={fieldLabel}>Read first</span>
          <div className="flex flex-wrap gap-x-4 gap-y-1.5">
            {others.map((other) => {
              const isBrought = earlier.has(other.key) && !ticks.includes(other.key) // by another tick
              return (
                <label key={other.key} className={`flex min-w-0 items-center gap-1.5 ${isBrought ? 'text-muted' : ''}`}>
                  <input
                    type="checkbox"
                    className="shrink-0 accent-indigo-solid"
                    checked={earlier.has(other.key)}
                    disabled={isBrought}
                    onChange={(e) => onChange(setReadFirst(draft, route.key, other.key, e.target.checked))}
                  />
                  <span className="wrap-anywhere">{routeLabel(other)}</span>
                </label>
              )
            })}
          </div>
          {shown.length > 0 && (
            <ul aria-label="Why" className="mt-1.5 flex flex-col gap-2">
              {lines.map((proven) => (
                <li key={proven[0].line_id} className="wrap-anywhere">
                  <span className="font-medium">{proven.map(({ other }) => routeLabel(draft.find((r) => r.key === other)!)).join(', ')}</span>{' '}
                  {proven[0].why}
                  <span className="block text-muted"><span lang="ja">{proven[0].quote}</span> <LineLink slug={slug} id={proven[0].line_id} newTab /></span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

/** One route and its scripts, or the scripts in no route. Every change goes to `onChange`; nothing is saved here. */
export function RouteEditor({ slug, draft, files, selected, ticked, onChange, onTick, onDelete, reasons, onEmptied, nameRef, width }: RouteEditorProps): JSX.Element {
  const route = draft.find((r) => r.key === selected)
  const names = useMemo(() => scriptNames(files), [files])
  const byId = useMemo(() => new Map(files.map((file) => [file.id, file])), [files])
  const scripts = route ? route.scripts.flatMap((id) => byId.get(id) ?? []) : unrouted(draft, files)

  const targets = [
    ...draft.filter((r) => r !== route).map((r) => ({ value: String(r.key), label: routeLabel(r) })),
    ...(route ? [{ value: '', label: NOT_IN_A_ROUTE }] : []),
  ]
  const [picked, setPicked] = useState(targets[0]?.value ?? '')
  const target = targets.some((t) => t.value === picked) ? picked : targets[0]?.value ?? ''
  const moving = scripts.filter((script) => ticked.has(script.id)).map((script) => script.id)

  const move = () => {
    // The focus goes to the script that takes the place of the moved ones, so sorting goes on from there.
    const next = scripts[scripts.findLastIndex((script) => ticked.has(script.id)) + 1]
      ?? scripts.findLast((script) => !ticked.has(script.id))
    flushSync(() => {
      onChange(moveScripts(draft, moving, target === '' ? null : Number(target)))
      onTick(new Set())
    })
    if (next) document.getElementById(scriptBoxId(next.id))?.focus()
    else onEmptied()
  }

  return (
    // Clipped, not hidden: a hidden overflow would keep the footer from sticking to the bottom of a phone's one long column.
    <Card
      className={`@container flex min-h-0 min-w-0 flex-col overflow-clip ${width ? 'shrink-0' : 'flex-1 max-[720px]:flex-none'}`}
      style={{ width }}
    >
      <ScrollRegion label={route ? routeLabel(route) : NOT_IN_A_ROUTE} className="flex-1 px-4 py-4">
        <div className="grid grid-cols-[minmax(0,1fr)] gap-x-8 gap-y-3 @min-[620px]:grid-cols-[280px_minmax(0,1fr)]">
          {route
            ? <RouteFields slug={slug} route={route} draft={draft} onChange={onChange} reasons={reasons} nameRef={nameRef} />
            : <h3 className="text-pane font-semibold">{NOT_IN_A_ROUTE}</h3>}
          <RouteScripts
            scripts={scripts}
            names={names}
            ticked={ticked}
            onTick={targets.length > 0 ? onTick : undefined}
            onMove={route && ((id, to) => onChange(moveScript(draft, route.key, id, to)))}
          />
        </div>
      </ScrollRegion>
      {(route || moving.length > 0) && (
        <footer className="flex flex-wrap items-center gap-2 border-t border-rule bg-surface px-4 py-3 max-[720px]:sticky max-[720px]:bottom-0">
          {moving.length > 0 && (
            <>
              <label className="flex min-w-0 items-center gap-2">
                <span className="shrink-0">{`Move ${scriptsText(moving.length)} to`}</span>
                <select className={`${SELECT} min-w-0 max-w-60`} value={target} onChange={(e) => setPicked(e.target.value)}>
                  {targets.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
              </label>
              <button type="button" className={secondaryButton} onClick={move}>Move</button>
            </>
          )}
          {route && <button type="button" className={`${dangerButton} ml-auto`} onClick={onDelete}>Delete route</button>}
        </footer>
      )}
    </Card>
  )
}
