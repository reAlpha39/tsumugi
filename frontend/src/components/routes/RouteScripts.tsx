import type { JSX } from 'react'
import type { FileOut } from '../../types'
import { quietButton } from '../common/buttons'
import { linesText, scriptBoxId, scriptsText } from './routeText'
import type { Step } from './routesDraft'
import { StepButtons } from './StepButtons'

/** The scripts of a route in reading order, or those in no route. */
export function RouteScripts({ scripts, names, ticked, onTick, onStep }: {
  scripts: FileOut[]
  names: Map<number, string>
  ticked: ReadonlySet<number>
  /** Left out when there is nowhere to move a script to: then none can be ticked. */
  onTick?: (ticked: ReadonlySet<number>) => void
  /** Left out for scripts that stand in name order. */
  onStep?: (id: number, step: Step) => void
}): JSX.Element {
  const count = scripts.filter((script) => ticked.has(script.id)).length
  // On a phone Up and Down leave no room for the name, so it takes a row of its own above them.
  const [rowWraps, nameWraps, linesWrap] = onStep
    ? ['max-[720px]:flex-wrap', 'max-[720px]:basis-full', 'max-[720px]:flex-1 max-[720px]:pl-5']
    : ['', '', '']
  const nameClass = `flex min-w-0 flex-1 items-center gap-2 ${nameWraps}`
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
      <ul>
        {scripts.map((script, index) => {
          const name = names.get(script.id) ?? script.relative_path
          const label = <span className="wrap-anywhere">{name}</span>
          return (
            <li key={script.id} className={`flex min-h-10 items-center gap-x-3 border-t border-rule py-1 ${rowWraps}`}>
              {onTick ? (
                <label className={nameClass}>
                  <input
                    id={scriptBoxId(script.id)}
                    type="checkbox"
                    className="shrink-0 accent-indigo-solid"
                    checked={ticked.has(script.id)}
                    onChange={() => toggle(script.id)}
                  />
                  {label}
                </label>
              ) : (
                <span className={nameClass}>{label}</span>
              )}
              <span className={`shrink-0 text-meta text-muted ${linesWrap}`}>{linesText(script.lines)}</span>
              {onStep && (
                <StepButtons name={name} index={index} count={scripts.length} onStep={(step) => onStep(script.id, step)} className={`${quietButton} px-2!`} />
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
