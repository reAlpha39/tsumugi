import { Pause, Play, Square, TriangleAlert, type LucideIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { ApiError } from '../../services/api'
import type { JobOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { SELECT } from '../common/controls'
import { Pill, type PillTone } from '../common/Pill'
import { formatElapsed } from './figures'
import { batchWait } from './stages'
import { showError } from '../common/toast'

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

/** The run state as a shape plus a word: a coloured dot, or an icon when one says more. */
function runState(job: JobOut | null): { word: string; tone: PillTone; Icon?: LucideIcon; hollow?: boolean } {
  if (!job) return { word: 'Not run yet', tone: 'neutral', hollow: true }
  switch (job.status) {
    case 'queued':
    case 'running':
      return { word: 'Running', tone: 'indigo' }
    case 'paused':
      return { word: 'Paused', tone: 'ochre' }
    case 'cancelled':
      return { word: job.finished_at ? 'Stopped' : 'Stopping', tone: 'neutral' }
    case 'failed':
      return { word: 'Failed', tone: 'crimson' }
    case 'done_with_errors':
      return { word: 'Finished with errors', tone: 'ochre', Icon: TriangleAlert }
    default:
      return { word: 'Finished', tone: 'moss' }
  }
}

const formatClock = (iso: string) => new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })

/** The current time, ticking each second while `live`. */
function useNow(live: boolean): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!live) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [live])
  return now
}

/** What the next run does with lines already accepted. */
const ACCEPTED_CHOICES = [
  { label: 'Skip accepted lines', review: false, fluency: false },
  { label: 'Also review accepted', review: true, fluency: false },
  { label: 'Also polish accepted', review: false, fluency: true },
  { label: 'Also review and polish', review: true, fluency: true },
]

interface RunHeaderProps {
  job: JobOut | null
  reviewReady: boolean
  fluencyReady: boolean
  onStart: (options: { review_accepted: boolean; fluency_accepted: boolean }) => Promise<void> | void
  onPause: () => Promise<void> | void
  onResume: () => Promise<void> | void
  onStop: () => Promise<void> | void
}

export function RunHeader({
  job,
  reviewReady = false,
  fluencyReady = false,
  onStart,
  onPause,
  onResume,
  onStop,
}: RunHeaderProps) {
  const [pending, setPending] = useState<string | null>(null) // the label of the button whose request is out
  const [reviewAccepted, setReviewAccepted] = useState(false)
  const [fluencyAccepted, setFluencyAccepted] = useState(false)
  const live = job !== null && job.finished_at === null
  // Each choice applies to one start: it is cleared once a run is live and whenever its runner is gone.
  if (reviewAccepted && (live || !reviewReady)) setReviewAccepted(false)
  if (fluencyAccepted && (live || !fluencyReady)) setFluencyAccepted(false)
  const now = useNow(live)
  const { word, tone, Icon: StateIcon, hollow } = runState(job)
  const begun = job ? (job.started_at ?? job.created_at) : null
  const elapsed = begun ? (job?.finished_at ? Date.parse(job.finished_at) : now) - Date.parse(begun) : 0

  const act = async (label: string, action: () => Promise<void> | void) => {
    setPending(label)
    try {
      await action()
    } catch (err) {
      showError(errorMessage(err))
    } finally {
      setPending(null)
    }
  }

  const button = (className: string, Icon: LucideIcon, label: string, action: () => Promise<void> | void) => (
    <button
      type="button"
      className={`${className} inline-flex items-center justify-center gap-1.5 max-[720px]:h-10 max-[720px]:flex-1`}
      disabled={pending !== null}
      aria-busy={pending === label}
      onClick={() => void act(label, action)}
    >
      {pending === label ? <ButtonSpinner on /> : <Icon size={14} aria-hidden="true" />}
      {label}
    </button>
  )
  let buttons: ReactNode = null
  const canResume = !live && (job?.status === 'cancelled' || job?.status === 'failed')
  if (!live) {
    buttons = (
      <>
        {canResume && button(primaryButton, Play, 'Resume', onResume)}
        {(reviewReady || fluencyReady) && (
          // Beside Run pipeline, the only button it applies to; on a phone a row of its own above them.
          <select
            aria-label="Accepted lines"
            className={`${SELECT} max-[720px]:order-first max-[720px]:h-10 max-[720px]:w-full`}
            disabled={pending !== null}
            value={ACCEPTED_CHOICES.findIndex((c) => c.review === reviewAccepted && c.fluency === fluencyAccepted)}
            onChange={(e) => {
              const choice = ACCEPTED_CHOICES[Number(e.target.value)]!
              setReviewAccepted(choice.review)
              setFluencyAccepted(choice.fluency)
            }}
          >
            {ACCEPTED_CHOICES.map((c, i) =>
              (c.review && !reviewReady) || (c.fluency && !fluencyReady) ? null : <option key={c.label} value={i}>{c.label}</option>,
            )}
          </select>
        )}
        {button(canResume ? secondaryButton : primaryButton, Play, 'Run pipeline', () =>
          onStart({
            review_accepted: reviewReady && reviewAccepted,
            fluency_accepted: fluencyReady && fluencyAccepted,
          }),
        )}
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
        {button(primaryButton, Play, 'Resume', onResume)}
        {button(stopClass, Square, 'Stop', onStop)}
      </>
    )
  else if (job.status === 'cancelled') buttons = <p className="text-muted max-[720px]:w-full">Stopping after the current chunk</p>

  return (
    <header>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="whitespace-nowrap text-page font-semibold">Pipeline</h1>
        <Pill tone={tone}>
          {StateIcon ? (
            <StateIcon size={14} aria-hidden="true" className="shrink-0" />
          ) : (
            <span
              aria-hidden="true"
              className={`inline-block size-2 shrink-0 rounded-full ${hollow ? 'border border-current' : 'bg-current'}`}
            />
          )}
          {word}
        </Pill>
        {batchWait(job) && <Pill tone="ochre">Waiting for batch</Pill>}
        {begun && (
          <span className="text-muted max-[720px]:basis-full">
            {formatElapsed(elapsed)}, started {formatClock(begun)}
          </span>
        )}
        <div className="ml-auto flex items-center gap-2 max-[720px]:ml-0 max-[720px]:w-full max-[720px]:flex-wrap">{buttons}</div>
      </div>
    </header>
  )
}
