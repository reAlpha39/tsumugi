import { Check, Minus } from 'lucide-react'
import { useId, useRef, useState } from 'react'
import { deleteRunnerKey, putRunnerKey, putRunners } from '../../services/api'
import type { Reasoning, RunnerConfig, RunnerUpdate, RunnerView } from '../../types'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { detailMessage } from '../common/errors'
import { Pill } from '../common/Pill'
import { fieldLabel, input } from './fieldStyles'
import { useBaseline, useReportDirty } from './useDirty'

const API_TIMEOUT = '120'
const AGY_TIMEOUT = '600' // the spec's 10 minutes for an agy chunk
const PARALLEL = '2'
const REASONING_HINT = 'Higher levels answer slower; raise the timeout if calls time out.'
const SLOW_LEVELS: Reasoning[] = ['low', 'medium', 'high']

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
  reasoning: Reasoning
  saved: RunnerView | null
}

interface RowSnapshot {
  name: string
  type: RunnerConfig['type']
  base_url: string
  model: string
  json_mode: boolean
  max_concurrency: string
  timeout_s: string
  reasoning: Reasoning
}

function toSnapshots(rows: Row[]): RowSnapshot[] {
  return rows.map((r) => ({
    name: r.name,
    type: r.type,
    base_url: r.base_url,
    model: r.model,
    json_mode: r.json_mode,
    max_concurrency: r.max_concurrency,
    timeout_s: r.timeout_s,
    reasoning: r.reasoning,
  }))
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
    reasoning: runner.reasoning,
    saved: runner,
  }
}

/** The rows as the configs to send, or the reason they cannot be sent. */
function toConfigs(rows: Row[]): RunnerUpdate[] | string {
  const configs: RunnerUpdate[] = []
  for (const [i, row] of rows.entries()) {
    const parallel = Number(row.max_concurrency)
    const timeout = Number(row.timeout_s)
    if (!Number.isInteger(parallel) || parallel < 1 || parallel > 8) return `Runner ${i + 1}: parallel must be a whole number from 1 to 8.`
    if (!Number.isFinite(timeout) || timeout <= 0 || row.timeout_s.trim() === '') return `Runner ${i + 1}: timeout must be more than 0 seconds.`
    const common = {
      name: row.name, model: row.model, max_concurrency: parallel, timeout_s: timeout,
      ...(row.saved && row.saved.name !== row.name ? { previous_name: row.saved.name } : {}),
    }
    // An agy runner has no endpoint; its json_mode and reasoning are placeholders the backend ignores.
    configs.push(
      row.type === 'agy'
        ? { ...common, type: 'agy', base_url: null, json_mode: true, reasoning: 'default' }
        : { ...common, type: 'api', base_url: row.base_url, json_mode: row.json_mode, reasoning: row.reasoning },
    )
  }
  return configs
}

/**
 * The row with another kind. The timeout default follows only while it still holds the other kind's default, so a typed
 * value stays. An agy runner ignores reasoning, so switching to agy resets it to Default.
 */
function withKind(row: Row, type: Row['type']): Row {
  if (type === 'agy') {
    const next = { ...row, type, reasoning: 'default' as const }
    return row.timeout_s === API_TIMEOUT ? { ...next, timeout_s: AGY_TIMEOUT, max_concurrency: PARALLEL } : next
  }
  if (row.timeout_s === AGY_TIMEOUT) return { ...row, type, timeout_s: API_TIMEOUT }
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
 * the field is emptied before the request goes out. A saved key shows only a fixed mask, never the key itself.
 */
function KeyField({ runner, onHasKey }: { runner: RunnerView; onHasKey: (hasKey: boolean) => void }) {
  const describedBy = useId()
  const [key, setKey] = useState('')
  const [replacing, setReplacing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const showStored = runner.has_key && !replacing

  const run = async (call: () => Promise<void>, hasKey: boolean, failure: string) => {
    setBusy(true)
    setError(null)
    try {
      await call()
      onHasKey(hasKey)
      setReplacing(false)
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
          value={showStored ? '••••••••' : key}
          readOnly={showStored}
          onChange={(e) => setKey(e.target.value)}
          className={`${input} max-w-xs`}
        />
        {showStored ? (
          <button type="button" className={secondaryButton} disabled={busy} aria-describedby={describedBy} onClick={() => setReplacing(true)}>
            Replace
          </button>
        ) : (
          <button type="button" className={secondaryButton} disabled={busy || key === ''} aria-describedby={describedBy} onClick={set}>
            Set key
          </button>
        )}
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
  usedByDraft?: string
  onDirtyChange?: (dirty: boolean) => void
}

/** The runner cards with add, remove and save, and a key field for each saved runner. */
export function RunnerEditor({ runners, onSaved, usedByDraft, onDirtyChange }: RunnerEditorProps) {
  const nextId = useRef(runners.length)
  const [rows, setRows] = useState<Row[]>(() => runners.map((runner, i) => toRow(i, runner)))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const { dirty, markSaved } = useBaseline(toSnapshots(rows))
  useReportDirty(dirty, onDirtyChange)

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
      { id: nextId.current++, name: '', type: 'api', base_url: '', model: '', json_mode: true, max_concurrency: PARALLEL, timeout_s: API_TIMEOUT, reasoning: 'default', saved: null },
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
      const newRows = views.map((runner) => toRow(nextId.current++, runner))
      setRows(newRows)
      markSaved(toSnapshots(newRows))
      onSaved(views)
      setSaved(true)
    } catch (err) {
      setError(detailMessage(err, 'Could not save the runners.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h3 className="text-pane font-semibold">Runners</h3>
        <button type="button" className={secondaryButton} onClick={add}>
          Add runner
        </button>
      </div>

      {rows.length === 0 ? (
        <p className="text-muted">No runners yet.</p>
      ) : (
        <div className="flex flex-col gap-3">
          {rows.map((row, i) => {
            const n = i + 1
            const isApi = row.type === 'api'
            const modelHint = `runner-${row.id}-model-hint`
            const keyable = row.saved && row.saved.name === row.name && row.saved.base_url === row.base_url ? row.saved : null
            const isUsedByDraft = Boolean(usedByDraft && row.saved && row.saved.name === usedByDraft)

            return (
              <Card as="section" key={row.id} aria-label={`Runner ${n}`} className="flex flex-col gap-3 p-4">
                <div className="flex flex-wrap items-start gap-3">
                  <label className="flex w-44 flex-col gap-1">
                    <span className={fieldLabel}>Name</span>
                    <input
                      aria-label={`Runner ${n} name`}
                      className={input}
                      value={row.name}
                      onChange={(e) => edit(row.id, { name: e.target.value })}
                    />
                  </label>
                  <label className="flex w-24 flex-col gap-1">
                    <span className={fieldLabel}>Kind</span>
                    <select
                      aria-label={`Runner ${n} kind`}
                      className={input}
                      value={row.type}
                      onChange={(e) => setKind(row.id, e.target.value as Row['type'])}
                    >
                      <option value="api">API</option>
                      <option value="agy">agy</option>
                    </select>
                  </label>
                  <label className="flex min-w-48 flex-1 flex-col gap-1">
                    <span className={fieldLabel}>Model</span>
                    <input
                      aria-label={`Runner ${n} model`}
                      aria-describedby={isApi ? undefined : modelHint}
                      className={input}
                      value={row.model}
                      onChange={(e) => edit(row.id, { model: e.target.value })}
                    />
                    {!isApi && (
                      <p id={modelHint} className="text-meta text-muted">
                        Copy the model id from the output of agy models.
                      </p>
                    )}
                  </label>
                  <label className="flex w-20 flex-col gap-1">
                    <span className={fieldLabel}>Parallel</span>
                    <input
                      type="number"
                      aria-label={`Runner ${n} parallel`}
                      className={input}
                      value={row.max_concurrency}
                      onChange={(e) => edit(row.id, { max_concurrency: e.target.value })}
                    />
                  </label>
                  <label className="flex w-24 flex-col gap-1">
                    <span className={fieldLabel}>Timeout (s)</span>
                    <input
                      type="number"
                      aria-label={`Runner ${n} timeout`}
                      className={input}
                      value={row.timeout_s}
                      onChange={(e) => edit(row.id, { timeout_s: e.target.value })}
                    />
                  </label>
                  <div className="pt-[21px]">
                    <button
                      type="button"
                      className={dangerButton}
                      aria-label={`Remove runner ${n}`}
                      onClick={() => remove(row.id)}
                    >
                      Remove
                    </button>
                  </div>
                </div>

                {isApi && (
                  <div className="flex flex-wrap items-center gap-3">
                    <label className="flex min-w-64 flex-1 flex-col gap-1">
                      <span className={fieldLabel}>Endpoint</span>
                      <input
                        aria-label={`Runner ${n} endpoint`}
                        className={input}
                        value={row.base_url}
                        onChange={(e) => edit(row.id, { base_url: e.target.value })}
                      />
                    </label>
                    <label className="flex items-center gap-2 pt-[21px]">
                      <input
                        type="checkbox"
                        aria-label={`Runner ${n} JSON mode`}
                        checked={row.json_mode}
                        onChange={(e) => edit(row.id, { json_mode: e.target.checked })}
                      />
                      <span className={fieldLabel}>JSON mode</span>
                    </label>
                    <label className="flex w-32 flex-col gap-1">
                      <span className={fieldLabel}>Reasoning</span>
                      <select
                        aria-label={`Runner ${n} reasoning`}
                        className={input}
                        value={row.reasoning}
                        onChange={(e) => edit(row.id, { reasoning: e.target.value as Reasoning })}
                      >
                        <option value="default">Default</option>
                        <option value="off">Off</option>
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                      </select>
                      {SLOW_LEVELS.includes(row.reasoning) && <p className="text-meta text-muted">{REASONING_HINT}</p>}
                    </label>
                  </div>
                )}

                {isApi && (
                  <div>
                    {keyable ? (
                      <KeyField runner={keyable} onHasKey={(hasKey) => edit(row.id, { saved: { ...keyable, has_key: hasKey } })} />
                    ) : (
                      <p className="text-meta text-muted">Save the runners first, then enter a key for this one.</p>
                    )}
                  </div>
                )}

                {isUsedByDraft && (
                  <div>
                    <Pill tone="indigo">Used by Draft</Pill>
                  </div>
                )}
              </Card>
            )
          })}
        </div>
      )}

      <p className="text-muted">Changing a runner's endpoint or kind, or removing it, deletes its stored key.</p>
      <div className="flex items-center gap-3">
        <button type="button" className={primaryButton} disabled={busy} onClick={() => void save()}>
          Save runners
        </button>
        {saved && <span role="status">Saved</span>}
      </div>
      {error && (
        <p role="alert" className="text-crimson">
          {error}
        </p>
      )}
    </div>
  )
}
