import type { JSX } from 'react'
import type { PrepareJob } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { scanJudgeCounts } from '../common/judgeCounts'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { formatStarted } from '../logs/format'

export interface SetupHeaderProps {
  job: PrepareJob | null
  pendingCount: number
  acceptAllCount: number
  hasProposals: boolean
  busy: boolean
  onRun: () => void | Promise<void>
  onRunDeclined: () => void | Promise<void>
  onStop: () => void | Promise<void>
  onAcceptAll: () => void | Promise<void>
  onRejectRemaining: () => void | Promise<void>
  onAudit: () => void | Promise<void>
  /** A term audit is queued or running; it and the Scan must not overlap. */
  auditRunning: boolean
}

/** Audit terms; while an audit is queued or running it spins and says so, on whichever Reference tab is open. */
export function AuditTermsButton({ running, disabled, className, onClick }: {
  running: boolean
  disabled: boolean
  className: string
  onClick: () => void | Promise<void>
}): JSX.Element {
  return (
    <BusyButton
      className={className}
      disabled={disabled || running}
      title="Find names rendered more than one way in the translated lines"
      onClick={() => onClick()}
    >
      <ButtonSpinner on={running} />
      {running ? 'Auditing terms' : 'Audit terms'}
    </BusyButton>
  )
}

function progressText(job: PrepareJob): string {
  return job.chunks_total === 0 ? 'Starting' : `Batch ${job.chunks_done} of ${job.chunks_total}`
}

/** The runner the job ran with, so a Reference scan says which model answered. */
function runnerText(job: PrepareJob): string | null {
  return job.runner?.name ? `with ${job.runner.name}` : null
}

function lastRunText(job: PrepareJob): string | null {
  const { proposed, declined, asked, candidates } = job.summary
  const counts = [
    proposed !== undefined ? `${proposed} proposed` : null,
    declined !== undefined ? `${declined} declined` : null,
    asked !== undefined && candidates ? `${asked} of ${candidates} terms checked` : null, // 0 or missing: nothing to count
  ].filter((part): part is string => part !== null)
  const at = job.finished_at ?? job.started_at
  if (at === null && counts.length === 0) return null
  const label = at === null ? 'Last run' : `Last run ${formatStarted(at)}`
  return counts.length === 0 ? label : `${label}: ${counts.join(', ')}`
}

function errorText(job: PrepareJob | null): string | null {
  if (!job?.error) return null
  if (job.status === 'failed' || job.status === 'cancelled') return `The last run stopped: ${job.error}`
  if (job.status === 'done_with_errors') return `Some batches failed: ${job.error}`
  return null
}

export function SetupHeader({
  job,
  pendingCount,
  acceptAllCount,
  hasProposals,
  busy,
  onRun,
  onRunDeclined,
  onStop,
  onAcceptAll,
  onRejectRemaining,
  onAudit,
  auditRunning,
}: SetupHeaderProps): JSX.Element {
  const isRunning = job?.status === 'queued' || job?.status === 'running'

  const summaryText = job ? (isRunning ? progressText(job) : lastRunText(job)) : null
  const summaryRunner = job ? runnerText(job) : null
  const summaryLine = [summaryText, summaryRunner, job ? scanJudgeCounts(job.summary) : null].filter(Boolean).join(' · ') || null
  const errorLine = errorText(job)

  return (
    <header className="flex flex-col gap-1 border-b border-rule pb-4">
      <div className="flex flex-wrap items-center gap-4">
        <div>
          <h1 className="whitespace-nowrap text-page font-semibold">Reference</h1>
          {summaryLine && (
            <p className="text-meta text-muted">{summaryLine}</p>
          )}
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <BusyButton
            className={`${primaryButton} order-4`}
            disabled={busy || isRunning || acceptAllCount === 0}
            onClick={() => onAcceptAll()}
          >
            Accept all {acceptAllCount}
          </BusyButton>
          {isRunning ? (
            <BusyButton
              className={`${dangerButton} order-1`}
              disabled={busy}
              onClick={() => onStop()}
            >
              Stop
            </BusyButton>
          ) : (
            <BusyButton
              className={`${secondaryButton} order-1`}
              disabled={busy || auditRunning}
              onClick={() => onRun()}
            >
              {hasProposals ? 'Rescan' : 'Scan'}
            </BusyButton>
          )}
          <AuditTermsButton
            className={`${secondaryButton} order-1`}
            running={auditRunning}
            disabled={busy || isRunning}
            onClick={onAudit}
          />
          {(hasProposals || job !== null) && (
            <BusyButton
              className={`${secondaryButton} order-2`}
              disabled={busy || isRunning || auditRunning}
              title="Ask about terms the agent declined before"
              onClick={() => onRunDeclined()}
            >
              Ask declined terms again
            </BusyButton>
          )}
          <BusyButton
            className={`${secondaryButton} order-3`}
            disabled={busy || isRunning || pendingCount === 0}
            onClick={() => onRejectRemaining()}
          >
            Reject remaining
          </BusyButton>
        </div>
      </div>
      {errorLine && (
        <p role="alert" className="mt-1 text-meta text-crimson">
          {errorLine}
        </p>
      )}
    </header>
  )
}
