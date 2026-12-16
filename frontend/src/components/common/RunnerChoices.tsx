import type { JSX } from 'react'
import type { RunnerChoice, RunnerType } from './runnerType'

const GROUPS: { type: RunnerType; label: string }[] = [
  { type: 'agy', label: 'AGY' },
  { type: 'codex', label: 'CODEX' },
  { type: 'api', label: 'API' },
]

/** Runner options grouped AGY, CODEX, then API, A to Z inside each; an empty group is left out. */
export function RunnerOptions({ runners }: { runners: RunnerChoice[] }): JSX.Element {
  return (
    <>
      {GROUPS.map(({ type, label }) => {
        // Anything that is not agy or codex counts as API.
        const members = runners
          .filter((r) => (r.type === 'agy' || r.type === 'codex' ? r.type : 'api') === type)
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

const LABEL: Record<RunnerType, string> = { agy: 'AGY', codex: 'CODEX', api: 'API' }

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
      aria-hidden="true"
      className={[
        'pointer-events-none absolute right-6 top-1/2 inline-flex h-[18px] -translate-y-1/2 items-center rounded-full bg-paper px-1.5 text-meta font-medium text-muted',
        disabled ? 'opacity-50' : '',
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {LABEL[type]}
    </span>
  )
}
