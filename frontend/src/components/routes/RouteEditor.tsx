import { useId, useMemo, useState, type JSX, type Ref } from 'react'
import { flushSync } from 'react-dom'
import type { FileOut } from '../../types'
import { dangerButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { SELECT } from '../common/controls'
import { ScrollRegion } from '../common/ScrollRegion'
import { fieldLabel, input } from '../settings/fieldStyles'
import { RouteScripts } from './RouteScripts'
import { NOT_IN_A_ROUTE, routeLabel, scriptBoxId, scriptNames, scriptsText } from './routeText'
import {
  moveRoute, moveScript, moveScripts, renameRoute, setReadFirst, unrouted, type DraftRoute,
} from './routesDraft'
import { StepButtons } from './StepButtons'

export interface RouteEditorProps {
  draft: DraftRoute[]
  files: FileOut[]
  /** The key of the route being edited; null shows the scripts in no route. */
  selected: number | null
  ticked: ReadonlySet<number>
  onChange: (draft: DraftRoute[]) => void
  onTick: (ticked: ReadonlySet<number>) => void
  onDelete: () => void
  /** The last script was moved away, so nothing here can take the focus. */
  onEmptied: () => void
  nameRef?: Ref<HTMLInputElement>
}

const ROW = 'grid grid-cols-[72px_minmax(0,1fr)] items-start gap-3'

function RouteFields({ route, draft, onChange, nameRef }: Pick<RouteEditorProps, 'draft' | 'onChange' | 'nameRef'> & { route: DraftRoute }): JSX.Element {
  const id = useId()
  const others = draft.filter((other) => other.key !== route.key)
  return (
    <div className="flex flex-col gap-3 pb-2">
      <div className={ROW}>
        <label htmlFor={`${id}-name`} className={`${fieldLabel} pt-2`}>Name</label>
        <div className="flex items-center gap-2">
          <input
            ref={nameRef}
            id={`${id}-name`}
            type="text"
            className={`${input} min-w-0 max-w-sm`}
            value={route.name}
            onChange={(e) => onChange(renameRoute(draft, route.key, e.target.value))}
          />
          <StepButtons
            name={routeLabel(route)}
            index={draft.indexOf(route)}
            count={draft.length}
            onStep={(step) => onChange(moveRoute(draft, route.key, step))}
            className={secondaryButton}
          />
        </div>
      </div>
      {others.length > 0 && (
        <div role="group" aria-labelledby={`${id}-first`} className={ROW}>
          <span id={`${id}-first`} className={`${fieldLabel} pt-0.5`}>Read first</span>
          <div className="flex flex-wrap gap-x-4 gap-y-1.5">
            {others.map((other) => (
              <label key={other.key} className="flex min-w-0 items-center gap-1.5">
                <input
                  type="checkbox"
                  className="shrink-0 accent-indigo-solid"
                  checked={route.before.includes(other.key)}
                  onChange={(e) => onChange(setReadFirst(draft, route.key, other.key, e.target.checked))}
                />
                <span className="wrap-anywhere">{routeLabel(other)}</span>
              </label>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

/** One route and its scripts, or the scripts in no route. Every change goes to `onChange`; nothing is saved here. */
export function RouteEditor({ draft, files, selected, ticked, onChange, onTick, onDelete, onEmptied, nameRef }: RouteEditorProps): JSX.Element {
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
    <Card className="flex min-h-0 min-w-0 flex-col overflow-clip max-[720px]:shrink-0">
      <ScrollRegion label={route ? routeLabel(route) : NOT_IN_A_ROUTE} className="flex-1 px-5 py-4 max-[720px]:px-4">
        {route
          ? <RouteFields route={route} draft={draft} onChange={onChange} nameRef={nameRef} />
          : <h3 className="pb-2 text-pane font-semibold">{NOT_IN_A_ROUTE}</h3>}
        <RouteScripts
          scripts={scripts}
          names={names}
          ticked={ticked}
          onTick={targets.length > 0 ? onTick : undefined}
          onStep={route && ((id, step) => onChange(moveScript(draft, route.key, id, step)))}
        />
      </ScrollRegion>
      {(route || moving.length > 0) && (
        <footer className="flex flex-wrap items-center gap-2 border-t border-rule bg-surface px-5 py-3 max-[720px]:sticky max-[720px]:bottom-0 max-[720px]:px-4">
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
