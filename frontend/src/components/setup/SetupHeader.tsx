import type { JSX } from 'react'
import type { PrepareJob } from '../../types'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'

export interface SetupHeaderProps {
  job: PrepareJob | null
  pendingCount: number
  hasProposals: boolean
  busy: boolean
  onRun: () => void
  onStop: () => void
  onAcceptAll: () => void
  onRejectRemaining: () => void
}

export function SetupHeader({
  job,
  pendingCount,
  hasProposals,
  busy,
  onRun,
  onStop,
  onAcceptAll,
  onRejectRemaining,
}: SetupHeaderProps): JSX.Element {
  const isRunning = job?.status === 'queued' || job?.status === 'running'

  let summaryText: string | null = null
  if (isRunning) {
    summaryText = `Batch ${job.chunks_done} of ${job.chunks_total}`
  } else if (
    job?.summary?.asked !== undefined &&
    job?.summary?.candidates !== undefined
  ) {
    summaryText = `${job.summary.asked} of ${job.summary.candidates} terms checked`
  }

  return (
    <header className="flex flex-col gap-1 border-b border-rule pb-4">
      <div className="flex flex-wrap items-center gap-4">
        <div>
          <h1 className="text-page font-semibold">Setup</h1>
          {summaryText && (
            <p className="text-meta text-muted">{summaryText}</p>
          )}
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {isRunning ? (
            <button
              type="button"
              className={dangerButton}
              disabled={busy}
              onClick={onStop}
            >
              Stop
            </button>
          ) : (
            <button
              type="button"
              className={secondaryButton}
              disabled={busy}
              onClick={onRun}
            >
              {hasProposals ? 'Run prepare again' : 'Run prepare'}
            </button>
          )}
          <button
            type="button"
            className={secondaryButton}
            disabled={busy || isRunning || pendingCount === 0}
            onClick={onRejectRemaining}
          >
            Reject remaining
          </button>
          <button
            type="button"
            className={primaryButton}
            disabled={busy || isRunning || pendingCount === 0}
            onClick={onAcceptAll}
          >
            Accept all {pendingCount}
          </button>
        </div>
      </div>
      {job?.error && (
        <p role="alert" className="mt-1 text-meta text-crimson">
          The last run stopped: {job.error}
        </p>
      )}
    </header>
  )
}
