import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, importProject } from '../../services/api'
import type { ImportSummary } from '../../types'

export const buttonClass =
  'h-8 rounded-control border border-indigo bg-indigo px-4 text-body font-medium text-surface disabled:opacity-50'

type State =
  | { kind: 'idle' }
  | { kind: 'busy' }
  | { kind: 'question' }
  | { kind: 'done'; summary: ImportSummary }
  | { kind: 'error'; message: string }

function errorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) return 'Could not reach the server.'
  const body = (err.body ?? {}) as { message?: unknown; file?: unknown; line?: unknown; reason?: unknown }
  if (err.detail === 'encrypted' && typeof body.message === 'string') return body.message
  if (err.detail === 'parse_error') {
    const where = `${String(body.file ?? '')}${body.line ? `:${String(body.line)}` : ''}`
    return `${where} ${String(body.reason ?? '')}`.trim()
  }
  return err.detail ?? 'The import failed.'
}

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
  const [state, setState] = useState<State>({ kind: 'idle' })
  const [encrypted, setEncrypted] = useState(false)
  const started = useRef(false)

  const run = useCallback(
    async (answer?: boolean) => {
      setState({ kind: 'busy' })
      try {
        const summary = await importProject(slug, answer)
        setState({ kind: 'done', summary })
        onImported?.(summary)
      } catch (err) {
        if (err instanceof ApiError && err.detail === 'needs_encryption_answer') setState({ kind: 'question' })
        else {
          setState({ kind: 'error', message: errorMessage(err) })
          onFailed?.()
        }
      }
    },
    [slug, onImported, onFailed],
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
      {state.kind === 'done' && (
        <>
          <p>
            Kept {state.summary.kept}, moved {state.summary.moved}, new {state.summary.new}, orphaned{' '}
            {state.summary.orphaned}
          </p>
          {state.summary.needs_unencrypted_dll && (
            <p className="text-muted">Encrypted game: version.dll will be installed with the patch.</p>
          )}
        </>
      )}
      {state.kind === 'error' && (
        <p role="alert" className="text-crimson">
          {state.message}
        </p>
      )}
    </div>
  )
}
