import { useId, type ReactNode } from 'react'
import { Card } from '../common/Card'
import { NoticeBox } from '../common/NoticeBox'
import { RunnerOptions, RunnerTypeTag } from '../common/RunnerChoices'
import { runnerTypeOf, TAGGED_SELECT, type RunnerChoice } from '../common/runnerType'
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
  runners: RunnerChoice[]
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
  const tagId = useId()
  const type = runnerTypeOf(runners, runner)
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
          <span className="relative block">
            <select
              aria-label="Runner"
              aria-describedby={type ? tagId : undefined}
              className={`${control} w-48${type ? ` ${TAGGED_SELECT}` : ''}`}
              value={runner}
              onChange={(e) => onRunner(e.target.value)}
            >
              <RunnerOptions runners={runners} />
            </select>
            {type && <RunnerTypeTag id={tagId} type={type} />}
          </span>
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
      {error && <NoticeBox tone="error" className="mt-2">{error}</NoticeBox>}
      {children && <div className="mt-3">{children}</div>}
    </Card>
  )
}
