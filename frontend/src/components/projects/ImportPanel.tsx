import { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { EngineContext, HostActionsContext, extractsByJob } from '../../context'
import { ApiError, importProject } from '../../services/api'
import type { EventOut, ImportSummary } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { NoticeBox } from '../common/NoticeBox'
import { importErrorMessage } from '../common/errors'
import { ActivityLog, type LogView } from '../run/ActivityLog'
import { GetScriptsPanel } from './GetScriptsPanel'
import { ImportResult } from './ImportResult'

export const buttonClass =
  'h-8 rounded-control border border-indigo-solid bg-indigo-solid px-4 text-body font-medium text-white disabled:opacity-50'

type State =
  | { kind: 'idle' }
  | { kind: 'busy' }
  | { kind: 'question' }
  | { kind: 'done'; summary: ImportSummary; viaScripts: boolean } // viaScripts: GetScriptsPanel made it and shows it
  | { kind: 'error'; message: string; needsScripts: boolean } // needsScripts: the raw scripts have to be got first

/** Runs the script import. `encrypted` is sent only after the backend asked for it. */
export function ImportPanel({
  slug,
  autoStart = false,
  onImported,
  onFailed,
}: {
  slug: string
  autoStart?: boolean
  onImported?: (summary: ImportSummary) => void
  onFailed?: () => void
}) {
  const hostActions = useContext(HostActionsContext)
  const byJob = extractsByJob(useContext(EngineContext)) // its extraction needs no host actions
  const [state, setState] = useState<State>({ kind: 'idle' })
  const [encrypted, setEncrypted] = useState(false)
  const [events, setEvents] = useState<EventOut[]>([])
  const [view, setView] = useState<LogView>('verbose')
  const started = useRef(false)

  const imported = useCallback(
    (summary: ImportSummary, viaScripts = false) => {
      setState({ kind: 'done', summary, viaScripts })
      onImported?.(summary)
    },
    [onImported],
  )

  const run = useCallback(
    async (answer?: boolean) => {
      setState({ kind: 'busy' })
      setEvents([]) // a new import's events replace the last one's at once
      try {
        const summary = await importProject(slug, answer)
        setEvents(summary.events ?? [])
        imported(summary)
      } catch (err) {
        if (err instanceof ApiError && err.detail === 'needs_encryption_answer') setState({ kind: 'question' })
        else {
          const needsScripts = err instanceof ApiError && (err.detail === 'encrypted' || err.detail === 'needs_extraction')
          setEvents(err instanceof ApiError ? ((err.body as { events?: EventOut[] } | null)?.events ?? []) : [])
          setState({ kind: 'error', message: importErrorMessage(err), needsScripts })
          onFailed?.()
        }
      }
    },
    [slug, imported, onFailed],
  )

  useEffect(() => {
    if (!autoStart || started.current) return
    started.current = true
    void run()
  }, [autoStart, run])

  const busy = state.kind === 'busy'
  return (
    <div className="flex flex-col gap-3">
      {state.kind === 'question' ? (
        <div className="flex flex-col gap-2">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={encrypted} onChange={(e) => setEncrypted(e.target.checked)} />
            This game uses encrypted archives
          </label>
          <div>
            <BusyButton className={buttonClass} onClick={() => run(encrypted)}>
              Continue
            </BusyButton>
          </div>
        </div>
      ) : (
        <div>
          <BusyButton className={buttonClass} disabled={busy} onClick={() => run()}>
            {busy ? 'Importing' : 'Import raw scripts'}
          </BusyButton>
        </div>
      )}
      {state.kind === 'done' && !state.viaScripts && <ImportResult summary={state.summary} />}
      {state.kind === 'error' && <NoticeBox tone="error">{state.message}</NoticeBox>}
      {events.length > 0 && (
        <div className="flex h-96 border border-rule">
          <ActivityLog events={events} view={view} onViewChange={setView} slug={slug} />
        </div>
      )}
      {/* Stays after it reports an import, for the agent's notes and its result; a new import takes it away. */}
      {(hostActions || byJob) && (state.kind === 'error' ? state.needsScripts : state.kind === 'done' && state.viaScripts) && (
        <GetScriptsPanel slug={slug} onImported={(summary) => imported(summary, true)} onFailed={onFailed} />
      )}
    </div>
  )
}
