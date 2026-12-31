import type { JSX } from 'react'
import type { ReferenceState } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { ActivityPill } from './ActivityPill'
import { MoreMenu } from './MoreMenu'
import { PageHead } from './PageHead'
import { isActive } from './runLine'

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

/** Why Accept waiting is off; nothing while it can be pressed. It leaves names, flagged entries and the style guide alone. */
function acceptAllHeld(state: ReferenceState, running: boolean): string | undefined {
  if (running) return 'Reference is running'
  if (state.accept_all > 0) return undefined
  return Object.values(state.tabs).some((n) => n > 0) ? 'What is waiting must be decided one by one' : 'Nothing is waiting'
}

export function ReferenceHeader({ slug, state, busy, onRun, onStop, onAudit, onStopAudit, onAcceptAll, onRejectAll }: ReferenceHeaderProps): JSX.Element {
  const running = isActive(state?.job ?? null)
  const auditing = isActive(state?.audit_job ?? null)

  return (
    <PageHead
      title="Reference"
      actions={
        <>
          {auditing ? (
            <BusyButton className={dangerButton} disabled={busy} onClick={onStopAudit}>Stop</BusyButton>
          ) : (
            <BusyButton className={secondaryButton} disabled={busy || running} onClick={onAudit}>Audit terms</BusyButton>
          )}
          <BusyButton className={secondaryButton} disabled={busy || running || !state?.accept_all} title={state ? acceptAllHeld(state, running) : undefined} onClick={onAcceptAll}>
            {state?.accept_all ? `Accept ${state.accept_all.toLocaleString('en-US')} waiting` : 'Accept all waiting'}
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
        </>
      }
    >
      <ActivityPill slug={slug} view="home" state={state} />
    </PageHead>
  )
}
