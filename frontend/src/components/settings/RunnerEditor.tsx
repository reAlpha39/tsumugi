import { useRef, useState } from 'react'
import { deleteRunnerKey, putRunnerKey, putRunners } from '../../services/api'
import type { Reasoning, RunnerConfig, RunnerUpdate, RunnerView } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { detailMessage } from '../common/errors'
import { Pill } from '../common/Pill'
import { fieldLabel, input } from './fieldStyles'
import { RunnerKeyField } from './RunnerKeyField'
import { useBaseline, useReportDirty } from './useDirty'
import { showError } from '../common/toast'

const API_TIMEOUT = '120'
const AGY_TIMEOUT = '600' // the spec's 10 minutes for an agy chunk
const PARALLEL = '2'
const LINES_PER_CALL = '30'
const REASONING_HINT = 'Higher levels answer slower; raise the timeout if calls time out.'
const SLOW_LEVELS: Reasoning[] = ['low', 'medium', 'high']
const STAGE_PILLS = [['draft', 'Draft'], ['review', 'Review'], ['fluency', 'Fluency']] as const
const BATCH_LABEL = 'Batch: about half price, answers in minutes to hours. Draft, Review and Fluency; other stages make normal calls.'

/** Mirrors the backend: the host is openrouter.ai or a subdomain of it. */
function isOpenRouter(baseUrl: string): boolean {
  try {
    const host = new URL(baseUrl).hostname
    return host === 'openrouter.ai' || host.endsWith('.openrouter.ai')
  } catch {
    return false
  }
}

/** A row as typed: the numbers stay text while editing, and `saved` is the runner as the server holds it. */
interface Row {
  id: number
  name: string
  type: RunnerConfig['type']
  base_url: string
  model: string
  json_mode: boolean
  structured_output: boolean
  max_concurrency: string
  chunk_size: string
  timeout_s: string
  reasoning: Reasoning
  batch: boolean
  saved: RunnerView | null
  /** A key typed but not yet sent. Held in the page only until Save is clicked. */
  key: string
  /** Replace was clicked on a locked card: the field is open for a new key. */
  replacing: boolean
  keyError: string | null
}

interface RowSnapshot {
  name: string
  type: RunnerConfig['type']
  base_url: string
  model: string
  json_mode: boolean
  structured_output: boolean
  max_concurrency: string
  chunk_size: string
  timeout_s: string
  reasoning: Reasoning
  batch: boolean
  /** A typed key counts as an edit; the key itself never leaves the page. */
  keyTyped: boolean
}

function toSnapshots(rows: Row[]): RowSnapshot[] {
  return rows.map((r) => ({
    name: r.name,
    type: r.type,
    base_url: r.base_url,
    model: r.model,
    json_mode: r.json_mode,
    structured_output: r.structured_output,
    max_concurrency: r.max_concurrency,
    chunk_size: r.chunk_size,
    timeout_s: r.timeout_s,
    reasoning: r.reasoning,
    batch: r.batch,
    keyTyped: r.key !== '',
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
    structured_output: runner.structured_output,
    max_concurrency: String(runner.max_concurrency),
    chunk_size: String(runner.chunk_size),
    timeout_s: String(runner.timeout_s),
    reasoning: runner.reasoning,
    batch: runner.batch,
    saved: runner,
    key: '',
    replacing: false,
    keyError: null,
  }
}

/** The rows as the configs to send, or the reason they cannot be sent. */
function toConfigs(rows: Row[]): RunnerUpdate[] | string {
  const configs: RunnerUpdate[] = []
  for (const [i, row] of rows.entries()) {
    const parallel = Number(row.max_concurrency)
    const timeout = Number(row.timeout_s)
    const lines = Number(row.chunk_size)
    if (!Number.isInteger(parallel) || parallel < 1 || parallel > 8) return `Runner ${i + 1}: parallel must be a whole number from 1 to 8.`
    if (!Number.isFinite(timeout) || timeout <= 0 || row.timeout_s.trim() === '') return `Runner ${i + 1}: timeout must be more than 0 seconds.`
    if (row.chunk_size.trim() === '' || !Number.isInteger(lines) || lines < 1 || lines > 100) return `Runner ${i + 1}: lines per call must be 1 to 100.`
    const common = {
      name: row.name, model: row.model, max_concurrency: parallel, chunk_size: lines, timeout_s: timeout,
      ...(row.saved && row.saved.name !== row.name ? { previous_name: row.saved.name } : {}),
    }
    // An agy runner has no endpoint; its json_mode and reasoning are placeholders the backend ignores, and it never batches.
    configs.push(
      row.type === 'agy'
        ? { ...common, type: 'agy', base_url: null, json_mode: true, structured_output: false, reasoning: 'default', batch: false }
        : { ...common, type: 'api', base_url: row.base_url, json_mode: row.json_mode, structured_output: row.json_mode && row.structured_output, reasoning: row.reasoning, batch: row.batch },
    )
  }
  return configs
}

/**
 * The row with another kind. The timeout default follows only while it still holds the other kind's default, so a typed
 * value stays. An agy runner ignores reasoning, so switching to agy resets it to Default.
 */
function withKind(row: Row, type: Row['type']): Row {
  // A typed key belongs to the kind it was typed on, so switching kind drops it and opens the field, even on a switch back.
  const next = { ...row, type, key: '', keyError: null, replacing: true }
  if (type === 'agy') {
    const agy = { ...next, reasoning: 'default' as const, batch: false }
    return row.timeout_s === API_TIMEOUT ? { ...agy, timeout_s: AGY_TIMEOUT, max_concurrency: PARALLEL } : agy
  }
  if (row.timeout_s === AGY_TIMEOUT) return { ...next, timeout_s: API_TIMEOUT }
  return next
}

interface RunnerEditorProps {
  runners: RunnerView[]
  /** The runners as the server saved them. */
  onSaved: (runners: RunnerView[]) => void
  usedBy?: Partial<Record<'draft' | 'review' | 'fluency', string>>
  onDirtyChange?: (dirty: boolean) => void
}

/** The runner cards with add, remove and save, and a key field for each saved runner. */
export function RunnerEditor({ runners, onSaved, usedBy, onDirtyChange }: RunnerEditorProps) {
  const nextId = useRef(runners.length)
  const [rows, setRows] = useState<Row[]>(() => runners.map((runner, i) => toRow(i, runner)))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [openId, setOpenId] = useState<number | null>(null)

  const { dirty, markSaved } = useBaseline(toSnapshots(rows))
  useReportDirty(dirty, onDirtyChange)

  // A removed saved runner is a change too, or deleting one would read "0 unsaved changes".
  const removed = runners.filter((saved) => !rows.some((row) => row.saved?.name === saved.name)).length
  const changedCount = removed + rows.filter((row) => !row.saved || JSON.stringify(toSnapshots([row])) !== JSON.stringify(toSnapshots([toRow(0, row.saved)]))).length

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
    const id = nextId.current++
    setRows((prev) => [
      ...prev,
      { id, name: '', type: 'api', base_url: '', model: '', json_mode: true, structured_output: false, max_concurrency: PARALLEL, chunk_size: LINES_PER_CALL, timeout_s: API_TIMEOUT, reasoning: 'default', batch: false, saved: null, key: '', replacing: false, keyError: null },
    ])
    setOpenId(id)
  }
  const remove = (id: number) => {
    setSaved(false)
    setRows((prev) => prev.filter((row) => row.id !== id))
  }

  const busyRef = useRef(false)

  const save = async () => {
    if (busyRef.current) return // a second click while the first is in flight sends nothing
    const configs = toConfigs(rows)
    if (typeof configs === 'string') {
      setError(configs)
      return
    }
    busyRef.current = true
    setSaved(false)
    setError(null)
    setBusy(true)
    // The typed keys are held only until this click: every field empties before any request goes out, and every key
    // error clears so an old one cannot linger on a keyless row for the length of the save.
    const typed = rows.map((row) => (row.type === 'api' ? row.key : ''))
    // The open row follows the save: the saved rows get new ids, so keep the same card open by its old position,
    // or open the card whose key failed so the owner can type it again.
    const openIndex = rows.findIndex((row) => row.id === openId)
    setRows((prev) => prev.map((row) => (row.key === '' && row.keyError === null ? row : { ...row, key: '', keyError: null })))
    try {
      const views = await putRunners(configs)
      const keyError: Record<number, string | undefined> = {}
      const savedViews: RunnerView[] = []
      // One key request at a time, in card order, named as the server returned the card.
      for (const [i, view] of views.entries()) {
        let stored = false
        const key = typed[i] ?? ''
        if (view.type === 'api' && key !== '') {
          try {
            await putRunnerKey(view.name, key)
            stored = true
          } catch (err) {
            keyError[i] = `Key not saved: ${detailMessage(err, 'Could not save the key.')}`
          }
        }
        savedViews.push(stored ? { ...view, has_key: true } : view)
      }
      const newRows = savedViews.map((runner, i) => ({
        ...toRow(nextId.current++, runner),
        // A failed key leaves its card open so the owner can type it again; otherwise the saved runner decides.
        replacing: keyError[i] !== undefined,
        keyError: keyError[i] ?? null,
      }))
      setRows(newRows)
      setOpenId(newRows[openIndex]?.id ?? null)
      markSaved(toSnapshots(newRows))
      onSaved(savedViews)
      setSaved(true)
    } catch (err) {
      const message = detailMessage(err, 'Could not save the runners.')
      showError(typed.some((key) => key !== '') ? `${message} Runners not saved; type the keys again.` : message)
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  const clear = async (id: number, name: string) => {
    if (busyRef.current) return
    busyRef.current = true
    setSaved(false)
    setError(null)
    setBusy(true)
    try {
      await deleteRunnerKey(name)
      setRows((prev) => prev.map((row) => (row.id === id ? { ...row, saved: row.saved && { ...row.saved, has_key: false }, replacing: false, key: '', keyError: null } : row)))
    } catch (err) {
      setRows((prev) => prev.map((row) => (row.id === id ? { ...row, keyError: detailMessage(err, 'Could not clear the key.') } : row)))
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="text-pane font-semibold">Runners</h3>
        <span className="text-meta text-muted">{runners.length}</span>
        <div className="ml-auto flex items-center gap-3">
          {changedCount > 0 && (
            <span className="text-meta text-ochre-ink">
              {changedCount === 1 ? '1 unsaved change' : `${changedCount} unsaved changes`}
            </span>
          )}
          <BusyButton className={primaryButton} disabled={busy || !dirty} onClick={() => save()}>
            Save runners
          </BusyButton>
          <button type="button" className={secondaryButton} onClick={add}>
            Add runner
          </button>
        </div>
      </div>

      {rows.length === 0 ? (
        <p className="text-muted">No runners yet.</p>
      ) : (
        <div className="flex flex-col gap-3">
          {rows.map((row, i) => {
            const n = i + 1
            const isApi = row.type === 'api'
            const modelHint = `runner-${row.id}-model-hint`
            const reasoningHint = `runner-${row.id}-reasoning-hint`
            const usedStages = STAGE_PILLS.filter(([stage]) => row.saved && usedBy?.[stage] === row.saved.name)

            return (
              <Card as="section" key={row.id} aria-label={`Runner ${n}`} className="@container flex flex-col p-0">
                <div className="flex items-center justify-between gap-3 px-4 py-3">
                  <div className="flex min-w-0 items-baseline gap-2">
                    <span className="truncate font-medium">{row.name || 'Untitled runner'}</span>
                    <span className="shrink-0 text-meta text-muted">{isApi ? 'API' : 'AGY'}</span>
                  </div>
                  <button type="button" className={secondaryButton} onClick={() => setOpenId(openId === row.id ? null : row.id)}>
                    {openId === row.id ? 'Close' : 'Edit'}
                  </button>
                </div>
                {openId === row.id && (
                <div className="redit flex flex-col gap-3 px-4 pb-4">
                  <div className="grid grid-cols-[176px_96px_minmax(192px,1fr)_80px_96px_96px] gap-3 @max-[850px]:grid-cols-3">
                  <label className="flex min-w-0 flex-col gap-1 @max-[850px]:col-span-2">
                    <span className={fieldLabel}>Name</span>
                    <input
                      aria-label={`Runner ${n} name`}
                      className={input}
                      autoFocus={openId === row.id && row.name === ''}
                      value={row.name}
                      onChange={(e) => edit(row.id, { name: e.target.value })}
                    />
                  </label>
                  <label className="flex min-w-0 flex-col gap-1">
                    <span className={fieldLabel}>Kind</span>
                    <select
                      aria-label={`Runner ${n} kind`}
                      className={input}
                      value={row.type}
                      onChange={(e) => setKind(row.id, e.target.value as Row['type'])}
                    >
                      <option value="api">API</option>
                      <option value="agy">AGY</option>
                    </select>
                  </label>
                  <label className="flex min-w-0 flex-col gap-1 @max-[850px]:col-span-3">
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
                  <label className="flex min-w-0 flex-col gap-1">
                    <span className={fieldLabel}>Parallel</span>
                    <input
                      type="number"
                      aria-label={`Runner ${n} parallel`}
                      className={input}
                      value={row.max_concurrency}
                      onChange={(e) => edit(row.id, { max_concurrency: e.target.value })}
                    />
                  </label>
                  <label className="flex min-w-0 flex-col gap-1">
                    <span className={fieldLabel}>Lines per call</span>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      aria-label={`Runner ${n} lines per call`}
                      title="How many lines go in one request. Lower it for a small model that drops lines; raise Parallel to keep the speed."
                      className={input}
                      value={row.chunk_size}
                      onChange={(e) => edit(row.id, { chunk_size: e.target.value })}
                    />
                  </label>
                  <label className="flex min-w-0 flex-col gap-1">
                    <span className={fieldLabel}>Timeout (s)</span>
                    <input
                      type="number"
                      aria-label={`Runner ${n} timeout`}
                      className={input}
                      value={row.timeout_s}
                      onChange={(e) => edit(row.id, { timeout_s: e.target.value })}
                    />
                  </label>
                </div>

                {isApi && (
                  <div className="grid grid-cols-[minmax(0,1fr)_128px] gap-3">
                    <label className="flex min-w-0 flex-col gap-1">
                      <span className={fieldLabel}>Endpoint</span>
                      <input
                        aria-label={`Runner ${n} endpoint`}
                        className={input}
                        value={row.base_url}
                        onChange={(e) => {
                          const base_url = e.target.value
                          // The box is hidden off OpenRouter, so a leftover tick would be saved unseen.
                          edit(row.id, isOpenRouter(base_url) ? { base_url } : { base_url, batch: false })
                        }}
                      />
                    </label>
                    <label className="flex w-32 flex-col gap-1">
                      <span className={fieldLabel}>Reasoning</span>
                      <select
                        aria-label={`Runner ${n} reasoning`}
                        aria-describedby={SLOW_LEVELS.includes(row.reasoning) ? reasoningHint : undefined}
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
                    </label>
                  </div>
                )}

                {/* Keep the slow-level hint below the endpoint and reasoning row. */}
                {isApi && SLOW_LEVELS.includes(row.reasoning) && (
                  <p id={reasoningHint} className="text-meta text-muted">
                    {REASONING_HINT}
                  </p>
                )}

                {isApi && (
                  <div>
                    <label className="flex items-center gap-2">
                      <input type="checkbox" aria-label={`Runner ${n} JSON mode`} checked={row.json_mode} onChange={(e) => edit(row.id, { json_mode: e.target.checked })} />
                      <span>JSON mode</span>
                    </label>
                    <p className="pl-6 text-meta text-muted">Asks for a JSON reply. Turn it off if replies fail or come back short.</p>
                  </div>
                )}

                {isApi && (
                  <div>
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        aria-label={`Runner ${n} Structured output`}
                        checked={row.json_mode && row.structured_output}
                        disabled={!row.json_mode}
                        onChange={(e) => edit(row.id, { structured_output: e.target.checked })}
                      />
                      <span>Structured output</span>
                    </label>
                    <p className="pl-6 text-meta text-muted">Sends each reply's shape as a schema. Turn it off if the provider refuses it.</p>
                  </div>
                )}

                {isApi && (
                  <RunnerKeyField
                    row={row}
                    busy={busy}
                    onKeyChange={(key) => edit(row.id, { key, keyError: null })}
                    onReplace={() => edit(row.id, { replacing: true })}
                    onClear={() => clear(row.id, row.saved?.name ?? row.name)}
                  />
                )}

                {isApi && isOpenRouter(row.base_url) && (
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      aria-label={`Runner ${n} batch`}
                      checked={row.batch}
                      onChange={(e) => edit(row.id, { batch: e.target.checked })}
                    />
                    <span>{BATCH_LABEL}</span>
                  </label>
                )}

                {usedStages.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {usedStages.map(([stage, label]) => (
                      <Pill key={stage} tone="indigo">{`Used by ${label}`}</Pill>
                    ))}
                  </div>
                )}
                <div className="flex items-center gap-3">
                  {row.saved ? (
                    <button type="button" className={dangerButton} onClick={() => remove(row.id)}>Remove runner</button>
                  ) : (
                    <button type="button" className={secondaryButton} onClick={() => remove(row.id)}>Cancel</button>
                  )}
                </div>
                </div>
                )}
              </Card>
            )
          })}
        </div>
      )}

      <p className="text-muted">Changing a runner's endpoint or kind, or removing it, deletes its stored key.</p>
      <div className="flex items-center gap-3">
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
