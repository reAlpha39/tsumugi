import { Check, Minus } from 'lucide-react'
import { useId, useRef, useState } from 'react'
import { deleteRunnerKey, putRunnerKey, putRunners } from '../../services/api'
import type { RunnerConfig, RunnerView } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'

const input = 'h-8 w-full rounded-control border border-rule bg-surface px-2 text-body'

const API_TIMEOUT = '120'
const AGY_TIMEOUT = '600' // the spec's 10 minutes for an agy chunk
const PARALLEL = '2'

/** A row as typed: the numbers stay text while editing, and `saved` is the runner as the server holds it. */
interface Row {
  id: number
  name: string
  type: RunnerConfig['type']
  base_url: string
  model: string
  json_mode: boolean
  max_concurrency: string
  timeout_s: string
  saved: RunnerView | null
}

function toRow(id: number, runner: RunnerView): Row {
  return {
    id,
    name: runner.name,
    type: runner.type,
    base_url: runner.base_url ?? '',
    model: runner.model,
    json_mode: runner.json_mode,
    max_concurrency: String(runner.max_concurrency),
    timeout_s: String(runner.timeout_s),
    saved: runner,
  }
}

/** The rows as the configs to send, or the reason they cannot be sent. */
function toConfigs(rows: Row[]): RunnerConfig[] | string {
  const configs: RunnerConfig[] = []
  for (const [i, row] of rows.entries()) {
    const parallel = Number(row.max_concurrency)
    const timeout = Number(row.timeout_s)
    if (!Number.isInteger(parallel) || parallel < 1 || parallel > 8) return `Runner ${i + 1}: parallel must be a whole number from 1 to 8.`
    if (!Number.isFinite(timeout) || timeout <= 0 || row.timeout_s.trim() === '') return `Runner ${i + 1}: timeout must be more than 0 seconds.`
    const common = { name: row.name, model: row.model, max_concurrency: parallel, timeout_s: timeout }
    // An agy runner has no endpoint; its json_mode is a placeholder the backend ignores.
    configs.push(
      row.type === 'agy'
        ? { ...common, type: 'agy', base_url: null, json_mode: true }
        : { ...common, type: 'api', base_url: row.base_url, json_mode: row.json_mode },
    )
  }
  return configs
}

/** The row with another kind. The timeout default follows only while it still holds the other kind's default, so a typed value stays. */
function withKind(row: Row, type: Row['type']): Row {
  if (type === 'agy' && row.timeout_s === API_TIMEOUT) return { ...row, type, timeout_s: AGY_TIMEOUT, max_concurrency: PARALLEL }
  if (type === 'api' && row.timeout_s === AGY_TIMEOUT) return { ...row, type, timeout_s: API_TIMEOUT }
  return { ...row, type }
}

function KeyStatus({ hasKey }: { hasKey: boolean }) {
  const Icon = hasKey ? Check : Minus
  return (
    <span className="flex items-center gap-1">
      <Icon size={14} aria-hidden="true" className={hasKey ? 'text-moss' : 'text-muted'} />
      {hasKey ? 'Key set' : 'No key'}
    </span>
  )
}

/**
 * Write-only key entry for a saved runner. The line beside the field names the endpoint the key is bound to, and
 * the field is emptied before the request goes out, so the key is never held in the page after the click.
 */
function KeyField({ runner, onHasKey }: { runner: RunnerView; onHasKey: (hasKey: boolean) => void }) {
  const describedBy = useId()
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = async (call: () => Promise<void>, hasKey: boolean, failure: string) => {
    setBusy(true)
    setError(null)
    try {
      await call()
      onHasKey(hasKey)
    } catch (err) {
      setError(detailMessage(err, failure))
    } finally {
      setBusy(false)
    }
  }

  const set = () => {
    const entered = key
    setKey('')
    void run(() => putRunnerKey(runner.name, entered), true, 'Could not save the key.')
  }

  return (
    <div className="flex flex-col gap-1">
      <p id={describedBy} className="text-meta text-muted">{`Key for ${runner.name} at ${runner.base_url}`}</p>
      <div className="flex items-center gap-2">
        <input
          type="password"
          autoComplete="new-password"
          aria-label={`API key for ${runner.name}`}
          aria-describedby={describedBy}
          value={key}
          onChange={(e) => setKey(e.target.value)}
          className={`${input} max-w-xs`}
        />
        <button type="button" className={secondaryButton} disabled={busy || key === ''} aria-describedby={describedBy} onClick={set}>
          Set key
        </button>
        <KeyStatus hasKey={runner.has_key} />
        {runner.has_key && (
          <button
            type="button"
            className={secondaryButton}
            disabled={busy}
            aria-describedby={describedBy}
            onClick={() => void run(() => deleteRunnerKey(runner.name), false, 'Could not clear the key.')}
          >
            Clear
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-crimson">
          {error}
        </p>
      )}
    </div>
  )
}

interface RunnerEditorProps {
  runners: RunnerView[]
  /** The runners as the server saved them. */
  onSaved: (runners: RunnerView[]) => void
}

/** The runner table with add, remove and save, and a key field for each saved runner. */
export function RunnerEditor({ runners, onSaved }: RunnerEditorProps) {
  const nextId = useRef(runners.length)
  const [rows, setRows] = useState<Row[]>(() => runners.map((runner, i) => toRow(i, runner)))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const edit = (id: number, patch: Partial<Row>) => {
    setSaved(false)
    setRows((prev) => prev.map((row) => (row.id === id ? { ...row, ...patch } : row)))
  }
  const setKind = (id: number, type: Row['type']) => {
    setSaved(false)
    setRows((prev) => prev.map((row) => (row.id === id ? withKind(row, type) : row)))
  }
  const add = () => {
    setSaved(false)
    setRows((prev) => [
      ...prev,
      { id: nextId.current++, name: '', type: 'api', base_url: '', model: '', json_mode: true, max_concurrency: PARALLEL, timeout_s: API_TIMEOUT, saved: null },
    ])
  }
  const remove = (id: number) => {
    setSaved(false)
    setRows((prev) => prev.filter((row) => row.id !== id))
  }

  const save = async () => {
    setSaved(false)
    const configs = toConfigs(rows)
    if (typeof configs === 'string') {
      setError(configs)
      return
    }
    setError(null)
    setBusy(true)
    try {
      const views = await putRunners(configs)
      setRows(views.map((runner) => toRow(nextId.current++, runner)))
      onSaved(views)
      setSaved(true)
    } catch (err) {
      setError(detailMessage(err, 'Could not save the runners.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <table className="w-full text-left">
        <thead className="text-meta text-muted">
          <tr>
            <th className="py-1 pr-2 font-medium">Name</th>
            <th className="py-1 pr-2 font-medium">Kind</th>
            <th className="py-1 pr-2 font-medium">Endpoint</th>
            <th className="py-1 pr-2 font-medium">Model</th>
            <th className="py-1 pr-2 font-medium">JSON mode</th>
            <th className="py-1 pr-2 font-medium">Parallel</th>
            <th className="py-1 pr-2 font-medium">Timeout (s)</th>
            <th />
          </tr>
        </thead>
        {rows.map((row, i) => {
          const n = i + 1
          const isApi = row.type === 'api'
          const modelHint = `runner-${row.id}-model-hint`
          const keyable = row.saved && row.saved.name === row.name && row.saved.base_url === row.base_url ? row.saved : null
          return (
            <tbody key={row.id} className="border-t border-rule">
              <tr>
                <td className="py-2 pr-2">
                  <input aria-label={`Runner ${n} name`} className={input} value={row.name} onChange={(e) => edit(row.id, { name: e.target.value })} />
                </td>
                <td className="py-2 pr-2">
                  <select aria-label={`Runner ${n} kind`} className={input} value={row.type} onChange={(e) => setKind(row.id, e.target.value as Row['type'])}>
                    <option value="api">API</option>
                    <option value="agy">agy</option>
                  </select>
                </td>
                <td className="py-2 pr-2">
                  {isApi && <input aria-label={`Runner ${n} endpoint`} className={input} value={row.base_url} onChange={(e) => edit(row.id, { base_url: e.target.value })} />}
                </td>
                <td className="py-2 pr-2">
                  <input aria-label={`Runner ${n} model`} aria-describedby={isApi ? undefined : modelHint} className={input} value={row.model} onChange={(e) => edit(row.id, { model: e.target.value })} />
                  {!isApi && (
                    <p id={modelHint} className="mt-1 text-meta text-muted">
                      Copy the model id from the output of agy models.
                    </p>
                  )}
                </td>
                <td className="py-2 pr-2">
                  {isApi && <input type="checkbox" aria-label={`Runner ${n} JSON mode`} checked={row.json_mode} onChange={(e) => edit(row.id, { json_mode: e.target.checked })} />}
                </td>
                <td className="w-20 py-2 pr-2">
                  <input type="number" aria-label={`Runner ${n} parallel`} className={input} value={row.max_concurrency} onChange={(e) => edit(row.id, { max_concurrency: e.target.value })} />
                </td>
                <td className="w-24 py-2 pr-2">
                  <input type="number" aria-label={`Runner ${n} timeout`} className={input} value={row.timeout_s} onChange={(e) => edit(row.id, { timeout_s: e.target.value })} />
                </td>
                <td className="py-2">
                  <button type="button" className={secondaryButton} aria-label={`Remove runner ${n}`} onClick={() => remove(row.id)}>
                    Remove
                  </button>
                </td>
              </tr>
              {isApi && (
                <tr>
                  <td colSpan={8} className="pb-3">
                    {keyable ? (
                      <KeyField runner={keyable} onHasKey={(hasKey) => edit(row.id, { saved: { ...keyable, has_key: hasKey } })} />
                    ) : (
                      <p className="text-meta text-muted">Save the runners first, then enter a key for this one.</p>
                    )}
                  </td>
                </tr>
              )}
            </tbody>
          )
        })}
      </table>
      <p className="mt-2 text-muted">Changing a runner's endpoint or kind, or removing it, deletes its stored key.</p>
      <div className="mt-3 flex items-center gap-3">
        <button type="button" className={secondaryButton} onClick={add}>
          Add runner
        </button>
        <button type="button" className={primaryButton} disabled={busy} onClick={() => void save()}>
          Save runners
        </button>
        {saved && <span role="status">Saved</span>}
      </div>
      {error && (
        <p role="alert" className="mt-2 text-crimson">
          {error}
        </p>
      )}
    </div>
  )
}
