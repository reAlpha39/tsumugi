import { Pause, Play, Square, type LucideIcon } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { ApiError } from '../../services/api'
import type { AcceptedOptions, JobOut, RunScope } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { Pill } from '../common/Pill'
import { RunDialog } from './RunDialog'
import { runLook } from './runLook'
import { LiveTime, StatePill } from './RunState'
import { batchWait } from './stages'
import { showError, showInfo } from '../common/toast'

const buttonLayout = 'inline-flex items-center justify-center gap-1.5 max-[720px]:h-10 max-[720px]:flex-1'
const stopClass = 'h-8 rounded-control border border-crimson bg-surface px-4 text-body font-medium text-crimson disabled:opacity-50'

const MESSAGES: Record<string, string> = {
  'no draft runner': 'Choose a draft runner in Settings first.',
  'no review runner': 'Choose a review runner in Settings, or turn Review off.',
  'no fluency runner': 'Choose a fluency runner in Settings, or turn Fluency off.',
  'no escalate runner': 'Choose an escalate runner in Settings, or turn Escalate off.',
  'no judge runner': 'Choose a judge runner in Settings, or turn the Judge off.',
  'no fallback runner': 'Choose a fallback runner in Settings, or turn Fallback off.',
  'a run is already active': 'A run is already active.',
}

function errorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) return 'Could not reach the server.'
  return (err.detail && MESSAGES[err.detail]) ?? err.detail ?? 'The request failed.'
}

/** What a press says once the server took it. Calls already out still end, so Pause and Stop are under way, not done. */
const ANSWER: Record<string, string> = { 'Run pipeline': 'Run started.', Resume: 'Run resumed.', Pause: 'Pausing the run.', Stop: 'Stopping the run.' }

interface RunHeaderProps {
  slug: string
  job: JobOut | null
  reviewReady: boolean
  fluencyReady: boolean
  onStart: (scope: RunScope, options: AcceptedOptions) => Promise<void> | void
  onPause: () => Promise<void> | void
  onResume: () => Promise<void> | void
  onStop: () => Promise<void> | void
}

export function RunHeader({
  slug,
  job,
  reviewReady = false,
  fluencyReady = false,
  onStart,
  onPause,
  onResume,
  onStop,
}: RunHeaderProps) {
  const [pending, setPending] = useState<string | null>(null) // the label of the button whose request is out
  const [picking, setPicking] = useState(false) // the popup; a run that goes live elsewhere leaves it open
  const live = job !== null && job.finished_at === null
  const begun = job ? (job.started_at ?? job.created_at) : null

  const act = async (label: string, action: () => Promise<void> | void) => {
    setPending(label)
    try {
      await action()
      showInfo(ANSWER[label])
      return true
    } catch (err) {
      showError(errorMessage(err))
      return false
    } finally {
      setPending(null)
    }
  }

  const start = async (scope: RunScope, options: AcceptedOptions) => {
    if (await act('Run pipeline', () => onStart(scope, options))) setPicking(false)
  }

  const button = (className: string, Icon: LucideIcon, label: string, action: () => Promise<void> | void) => (
    <button
      type="button"
      className={`${className} ${buttonLayout}`}
      disabled={pending !== null}
      aria-busy={pending === label}
      onClick={() => void act(label, action)}
    >
      {pending === label ? <ButtonSpinner on /> : <Icon size={14} aria-hidden="true" />}
      {label}
    </button>
  )
  /** The pressed button until the run really pauses or stops: calls already sent are still ending. */
  const ending = (className: string, label: string) => (
    <button type="button" className={`${className} ${buttonLayout}`} disabled aria-busy>
      <ButtonSpinner on />
      {label}
    </button>
  )
  let buttons: ReactNode = null
  const canResume = !live && (job?.status === 'cancelled' || job?.status === 'failed')
  if (!live) {
    buttons = (
      <>
        {canResume && button(primaryButton, Play, 'Resume', onResume)}
        <button
          type="button"
          className={`${canResume ? secondaryButton : primaryButton} ${buttonLayout}`}
          disabled={pending !== null}
          aria-busy={pending === 'Run pipeline'}
          onClick={() => setPicking(true)}
        >
          {pending === 'Run pipeline' ? <ButtonSpinner on /> : <Play size={14} aria-hidden="true" />}
          Run pipeline
        </button>
      </>
    )
  } else if (job.status === 'running' || job.status === 'queued')
    buttons = (
      <>
        {button(secondaryButton, Pause, 'Pause', onPause)}
        {button(stopClass, Square, 'Stop', onStop)}
      </>
    )
  else if (job.status === 'paused')
    buttons = (
      <>
        {job.pausing ? ending(secondaryButton, 'Pausing') : button(primaryButton, Play, 'Resume', onResume)}
        {button(stopClass, Square, 'Stop', onStop)}
      </>
    )
  else if (job.status === 'cancelled') buttons = ending(stopClass, 'Stopping')

  return (
    <header>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="whitespace-nowrap text-page font-semibold">Pipeline</h1>
        <StatePill look={runLook(job)} />
        {batchWait(job) && <Pill tone="ochre">Waiting for batch</Pill>}
        {begun && <LiveTime begun={begun} ended={job?.finished_at} className="text-muted max-[720px]:basis-full" />}
        <div className="ml-auto flex items-center gap-2 max-[720px]:ml-0 max-[720px]:w-full">{buttons}</div>
      </div>
      {picking && (
        <RunDialog
          slug={slug}
          reviewReady={reviewReady}
          fluencyReady={fluencyReady}
          busy={pending !== null}
          onRun={start}
          onClose={() => setPicking(false)}
        />
      )}
    </header>
  )
}
