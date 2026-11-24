import type { JSX } from 'react'

export type RunnerType = 'agy' | 'api'

export type RunnerChoice = {
  name: string
  type: RunnerType
  disabled?: boolean
  label?: string
}

/** Class for a select that carries a RunnerTypeTag: the name stops before the tag. */
export const TAGGED_SELECT = 'pr-16'

const GROUPS: { type: RunnerType; label: string }[] = [
  { type: 'agy', label: 'AGY' },
  { type: 'api', label: 'API' },
]

/** Runner options grouped AGY then API, A to Z inside each; an empty group is left out. */
export function RunnerOptions({ runners }: { runners: RunnerChoice[] }): JSX.Element {
  return (
    <>
      {GROUPS.map(({ type, label }) => {
        // Anything that is not agy counts as API.
        const members = runners
          .filter((r) => (r.type === 'agy' ? 'agy' : 'api') === type)
          .sort((a, b) => a.name.localeCompare(b.name))
        if (members.length === 0) return null
        return (
          <optgroup key={type} label={label}>
            {members.map((r) => (
              <option key={r.name} value={r.name} disabled={r.disabled}>
                {r.label ?? r.name}
              </option>
            ))}
          </optgroup>
        )
      })}
    </>
  )
}

export function runnerTypeOf(
  runners: Pick<RunnerChoice, 'name' | 'type'>[],
  name: string | null | undefined,
): RunnerType | null {
  if (!name) return null
  return runners.find((r) => r.name === name)?.type ?? null
}

/** Absolutely positioned: the caller must wrap the select in a `relative` container. */
export function RunnerTypeTag({
  id,
  type,
  disabled,
}: {
  id: string
  type: RunnerType
  disabled?: boolean
}): JSX.Element {
  return (
    <span
      id={id}
      className={[
        'pointer-events-none absolute right-6 top-1/2 inline-flex h-[18px] -translate-y-1/2 items-center rounded-full bg-paper px-1.5 text-meta font-medium text-muted',
        disabled ? 'opacity-50' : '',
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {type === 'agy' ? 'AGY' : 'API'}
    </span>
  )
}
