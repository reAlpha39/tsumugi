import { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { IsHostContext } from '../../context'
import { ApiError, importProject } from '../../services/api'
import type { ImportSummary } from '../../types'
import { importErrorMessage } from '../common/errors'
import { GetScriptsPanel } from './GetScriptsPanel'
import { ImportResult } from './ImportResult'

export const buttonClass =
  'h-8 rounded-control border border-indigo bg-indigo px-4 text-body font-medium text-surface disabled:opacity-50'

type State =
  | { kind: 'idle' }
  | { kind: 'busy' }
  | { kind: 'question' }
  | { kind: 'done'; summary: ImportSummary }
  | { kind: 'error'; message: string; encrypted: boolean }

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
  const isHost = useContext(IsHostContext)
  const [state, setState] = useState<State>({ kind: 'idle' })
  const [encrypted, setEncrypted] = useState(false)
  const started = useRef(false)

  const imported = useCallback(
    (summary: ImportSummary) => {
      setState({ kind: 'done', summary })
      onImported?.(summary)
    },
    [onImported],
  )

  const run = useCallback(
    async (answer?: boolean) => {
      setState({ kind: 'busy' })
      try {
        imported(await importProject(slug, answer))
      } catch (err) {
        if (err instanceof ApiError && err.detail === 'needs_encryption_answer') setState({ kind: 'question' })
        else {
          const encrypted = err instanceof ApiError && err.detail === 'encrypted'
          setState({ kind: 'error', message: importErrorMessage(err), encrypted })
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
            <button type="button" className={buttonClass} onClick={() => void run(encrypted)}>
              Continue
            </button>
          </div>
        </div>
      ) : (
        <div>
          <button type="button" className={buttonClass} disabled={busy} onClick={() => void run()}>
            {busy ? 'Importing' : 'Import scripts'}
          </button>
        </div>
      )}
      {state.kind === 'done' && <ImportResult summary={state.summary} />}
      {state.kind === 'error' && (
        <>
          <p role="alert" className="text-crimson">
            {state.message}
          </p>
          {state.encrypted && isHost && <GetScriptsPanel slug={slug} onImported={imported} />}
        </>
      )}
    </div>
  )
}
