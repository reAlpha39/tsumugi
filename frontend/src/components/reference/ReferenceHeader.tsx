import type { JSX } from 'react'
import { Link } from 'react-router'
import type { ReferenceState } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { MoreMenu } from './MoreMenu'
import { isActive, runLine } from './runLine'

export interface ReferenceHeaderProps {
  slug: string
  state: ReferenceState | null
  busy: boolean
  onRun: (includeDeclined: boolean) => void
  onStop: () => void
  onAudit: () => void
  onStopAudit: () => void
  onAcceptAll: () => void
  onRejectAll: () => void
}

/** Why Accept all waiting is off; nothing while it can be pressed. It leaves names, flagged entries and the style guide alone. */
function acceptAllHeld(state: ReferenceState, running: boolean): string | undefined {
  if (running) return 'Reference is running'
  if (state.accept_all > 0) return undefined
  return Object.values(state.tabs).some((n) => n > 0) ? 'What is waiting must be decided one by one' : 'Nothing is waiting'
}

export function ReferenceHeader({ slug, state, busy, onRun, onStop, onAudit, onStopAudit, onAcceptAll, onRejectAll }: ReferenceHeaderProps): JSX.Element {
  const running = isActive(state?.job ?? null)
  const auditing = isActive(state?.audit_job ?? null)
  const line = state ? runLine(state.job, state.audit_job) : null

  return (
    <header className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-4 gap-y-1 max-[720px]:grid-cols-1 max-[720px]:gap-y-3">
      <h1 className="whitespace-nowrap text-page font-semibold">Reference</h1>
      <div className="flex flex-wrap items-center justify-end gap-2 max-[720px]:justify-start">
        {auditing ? (
          <BusyButton className={dangerButton} disabled={busy} onClick={onStopAudit}>Stop</BusyButton>
        ) : (
          <BusyButton className={secondaryButton} disabled={busy || running} onClick={onAudit}>Audit terms</BusyButton>
        )}
        <BusyButton className={secondaryButton} disabled={busy || running || !state?.accept_all} title={state ? acceptAllHeld(state, running) : undefined} onClick={onAcceptAll}>
          Accept all waiting
        </BusyButton>
        {running ? (
          <BusyButton className={dangerButton} disabled={busy} onClick={onStop}>Stop</BusyButton>
        ) : (
          <BusyButton className={primaryButton} disabled={busy || auditing} onClick={() => onRun(false)}>Run Reference</BusyButton>
        )}
        <MoreMenu
          declined={state?.declined ?? 0}
          rejectAll={state?.reject_all ?? 0}
          askDisabled={busy || running || auditing}
          rejectDisabled={busy || running || !state?.reject_all}
          onAsk={() => onRun(true)}
          onReject={onRejectAll}
        />
      </div>
      {line && (
        <p className="col-span-full flex items-center gap-2 text-meta text-muted">
          <span className={line.tone === 'crimson' ? 'text-crimson' : undefined}>{line.text}</span>
          {line.logs && (
            <>
              <span aria-hidden="true">·</span>
              <Link to={state?.job ? `/p/${slug}/logs?run=${state.job.id}` : `/p/${slug}/logs`} className="text-indigo hover:underline">Logs</Link>
            </>
          )}
        </p>
      )}
    </header>
  )
}
