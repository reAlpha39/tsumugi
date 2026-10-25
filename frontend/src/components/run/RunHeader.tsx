import { Pause, Play, Square, TriangleAlert, type LucideIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { ApiError } from '../../services/api'
import type { JobOut } from '../../types'
import { buttonClass } from '../projects/ImportPanel'

const secondaryClass = 'h-8 rounded-control border border-rule bg-surface px-4 text-body font-medium text-ink disabled:opacity-50'
const stopClass = 'h-8 rounded-control border border-crimson bg-surface px-4 text-body font-medium text-crimson disabled:opacity-50'

const MESSAGES: Record<string, string> = {
  'no draft runner': 'Choose a draft runner in Settings first.',
  'a run is already active': 'A run is already active.',
}

function errorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) return 'Could not reach the server.'
  return (err.detail && MESSAGES[err.detail]) ?? err.detail ?? 'The request failed.'
}

/** The run state as a shape plus a word: a coloured dot, or an icon when one says more. */
function runState(job: JobOut | null): { word: string; dot: string; Icon?: LucideIcon } {
  if (!job) return { word: 'Not run yet', dot: 'border border-muted' }
  switch (job.status) {
    case 'queued':
    case 'running':
      return { word: `Running, ${job.stage} stage`, dot: 'bg-indigo-solid' }
    case 'paused':
      return { word: 'Paused', dot: 'bg-ochre' }
    case 'cancelled':
      return { word: job.finished_at ? 'Stopped' : 'Stopping', dot: 'bg-muted' }
    case 'failed':
      return { word: 'Failed', dot: 'bg-crimson' }
    case 'done_with_errors':
      return { word: 'Finished with errors', dot: 'text-ochre-ink', Icon: TriangleAlert }
    default:
      return { word: 'Finished', dot: 'bg-moss' }
  }
}

function formatElapsed(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  if (s < 60) return `${s} s`
  if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`
  return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`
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

interface RunHeaderProps {
  job: JobOut | null
  onStart: () => Promise<void> | void
  onPause: () => Promise<void> | void
  onResume: () => Promise<void> | void
  onStop: () => Promise<void> | void
}

export function RunHeader({ job, onStart, onPause, onResume, onStop }: RunHeaderProps) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const live = job !== null && job.finished_at === null
  const now = useNow(live)
  const { word, dot, Icon: StateIcon } = runState(job)
  const begun = job ? (job.started_at ?? job.created_at) : null
  const elapsed = begun ? (job?.finished_at ? Date.parse(job.finished_at) : now) - Date.parse(begun) : 0

  const act = async (action: () => Promise<void> | void) => {
    setPending(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setPending(false)
    }
  }

  const button = (className: string, Icon: LucideIcon, label: string, action: () => Promise<void> | void) => (
    <button
      type="button"
      className={`${className} inline-flex items-center gap-1.5`}
      disabled={pending}
      onClick={() => void act(action)}
    >
      <Icon size={14} aria-hidden="true" />
      {label}
    </button>
  )
  let buttons: ReactNode = null
  if (!live) buttons = button(buttonClass, Play, 'Run pipeline', onStart)
  else if (job.status === 'running' || job.status === 'queued')
    buttons = (
      <>
        {button(secondaryClass, Pause, 'Pause', onPause)}
        {button(stopClass, Square, 'Stop', onStop)}
      </>
    )
  else if (job.status === 'paused')
    buttons = (
      <>
        {button(buttonClass, Play, 'Resume', onResume)}
        {button(stopClass, Square, 'Stop', onStop)}
      </>
    )
  else if (job.status === 'cancelled') buttons = <p className="text-muted">Stopping after the current chunk</p>

  return (
    <header className="flex items-start justify-between gap-6 border-b border-rule px-6 py-4">
      <div>
        <div className="flex items-baseline gap-3">
          <h1 className="text-page font-semibold">Run</h1>
          <span className="inline-flex items-center gap-1.5 font-medium">
            {StateIcon ? (
              <StateIcon size={14} aria-hidden="true" className={dot} />
            ) : (
              <span className={`inline-block size-2 rounded-full ${dot}`} aria-hidden="true" />
            )}
            {word}
          </span>
          {begun && (
            <span className="text-muted">
              {formatElapsed(elapsed)}, started {formatClock(begun)}
            </span>
          )}
        </div>
        <p className="mt-1 text-meta text-muted">
          Pause finishes the current chunk and waits. Stop ends the run; finished work is kept.
        </p>
        {error && (
          <p role="alert" className="mt-1 text-crimson">
            {error}
          </p>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-2">{buttons}</div>
    </header>
  )
}
