import type { ReactNode } from 'react'
import { Card } from '../common/Card'
import { primaryButton, secondaryButton } from '../common/buttons'
import { control, fieldLabel } from '../settings/fieldStyles'
import { isDirty, parseLineIds, type StageState } from './studioState'

export function TryCard({
  state,
  runners,
  runner,
  onRunner,
  onIds,
  onRandom,
  onRun,
  onStop,
  running,
  stopping,
  error,
  children,
}: {
  state: StageState
  runners: string[]
  runner: string
  onRunner: (value: string) => void
  onIds: (value: string) => void
  onRandom: () => void
  onRun: () => void
  onStop: () => void
  running: boolean
  stopping: boolean
  error: string | null
  children?: ReactNode
}) {
  const parsed = parseLineIds(state.idsText)
  return (
    <Card as="section" className="p-5">
      <h2 className="text-pane font-semibold">Try it</h2>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="flex min-w-64 flex-1 flex-col gap-1">
          <span className={fieldLabel}>Lines to try</span>
          <input
            aria-label="Lines to try"
            className={`${control} w-full`}
            value={state.idsText}
            onChange={(e) => onIds(e.target.value)}
          />
        </label>
        <button type="button" className={secondaryButton} onClick={onRandom}>
          Random lines
        </button>
        <label className="flex flex-col gap-1">
          <span className={fieldLabel}>Runner</span>
          <select
            aria-label="Runner"
            className={`${control} w-48`}
            value={runner}
            onChange={(e) => onRunner(e.target.value)}
          >
            {runners.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        {running ? (
          <button type="button" className={secondaryButton} disabled={stopping} onClick={onStop}>
            Stop
          </button>
        ) : (
          <button
            type="button"
            className={primaryButton}
            disabled={!runner || !parsed.ids.length || !!parsed.bad.length || parsed.tooMany}
            onClick={onRun}
          >
            {isDirty(state) ? 'Run both' : 'Run'}
          </button>
        )}
      </div>
      {parsed.bad.length > 0 && (
        <p role="alert" className="mt-2 text-crimson">
          Not a line id: {parsed.bad.join(', ')}
        </p>
      )}
      {parsed.tooMany && (
        <p role="alert" className="mt-2 text-crimson">
          At most 20 lines
        </p>
      )}
      {error && (
        <p role="alert" className="mt-2 text-crimson">
          {error}
        </p>
      )}
      {children && <div className="mt-3">{children}</div>}
    </Card>
  )
}
