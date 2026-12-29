import type { Reasoning, RunnerConfig, RunnerUpdate, RunnerView } from '../../../types'
import type { SortDir } from '../../common/SortHeading'

export const API_TIMEOUT = '120'
export const AGY_TIMEOUT = '600' // the spec's 10 minutes for an agy chunk
export const PARALLEL = '2'
export const LINES_PER_CALL = '30'

/** A runner as typed in its popup: the numbers stay text while editing, and a typed key is held only until Save. */
export interface RunnerDraft {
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
  /** A key typed but not yet sent. */
  key: string
  /** Replace was clicked on a locked card: the field is open for a new key. */
  replacing: boolean
  keyError: string | null
}

export type DraftField = 'name' | 'base_url' | 'max_concurrency' | 'chunk_size' | 'timeout_s'

/** The slot keys and the label each shows, in display order. */
export const STAGE_LABELS: readonly (readonly [string, string])[] = [
  ['draft', 'Draft'],
  ['autofix', 'Auto-fix'],
  ['review', 'Review'],
  ['fluency', 'Fluency'],
  ['escalate', 'Escalate'],
  ['judge', 'Judge'],
  ['fallback', 'Fallback'],
  ['prepare', 'Reference'],
  ['context', 'Context'],
  ['reading_order', 'Reading order'],
  ['extract', 'Extract'],
]

/** Mirrors the backend: the host is openrouter.ai or a subdomain of it. */
export function isOpenRouter(baseUrl: string): boolean {
  try {
    const host = new URL(baseUrl).hostname
    return host === 'openrouter.ai' || host.endsWith('.openrouter.ai')
  } catch {
    return false
  }
}

export function newDraft(): RunnerDraft {
  return {
    name: '', type: 'api', base_url: '', model: '', json_mode: true, structured_output: false,
    max_concurrency: PARALLEL, chunk_size: LINES_PER_CALL, timeout_s: API_TIMEOUT, reasoning: 'default', batch: false,
    key: '', replacing: false, keyError: null,
  }
}

export function draftOf(view: RunnerView): RunnerDraft {
  return {
    name: view.name,
    type: view.type,
    base_url: view.base_url ?? '',
    model: view.model,
    json_mode: view.json_mode,
    structured_output: view.structured_output,
    max_concurrency: String(view.max_concurrency),
    chunk_size: String(view.chunk_size),
    timeout_s: String(view.timeout_s),
    reasoning: view.reasoning,
    batch: view.batch,
    key: '',
    replacing: false,
    keyError: null,
  }
}

/**
 * The draft with another kind. The timeout default follows only while it still holds the other kind's default, so a typed
 * value stays. An agy runner ignores reasoning, so switching to agy resets it to Default; a codex runner keeps it.
 */
export function withKind(draft: RunnerDraft, type: RunnerDraft['type']): RunnerDraft {
  // A typed key belongs to the kind it was typed on, so switching kind drops it and opens the field, even on a switch back.
  const next = { ...draft, type, key: '', keyError: null, replacing: true }
  if (type !== 'api') {
    const cli = { ...next, reasoning: type === 'agy' ? ('default' as const) : draft.reasoning, batch: false }
    return draft.timeout_s === API_TIMEOUT ? { ...cli, timeout_s: AGY_TIMEOUT, max_concurrency: PARALLEL } : cli
  }
  if (draft.timeout_s === AGY_TIMEOUT) return { ...next, timeout_s: API_TIMEOUT }
  return next
}

/** Every field but `keyError` and `replacing`; a typed key counts as a change. */
export function sameDraft(a: RunnerDraft, b: RunnerDraft): boolean {
  const { keyError: _ae, replacing: _ar, ...left } = a
  const { keyError: _be, replacing: _br, ...right } = b
  return JSON.stringify(left) === JSON.stringify(right)
}

/** The server's rule for a runner name. */
const NAME_PATTERN = /^[A-Za-z0-9 ._-]{1,64}$/

/** The server's rule for an endpoint: an http or https URL with a host. */
function isHttpUrl(url: string): boolean {
  try {
    const parsed = new URL(url)
    return (parsed.protocol === 'http:' || parsed.protocol === 'https:') && parsed.hostname !== ''
  } catch {
    return false
  }
}

/** The reason each bad field cannot be sent. `otherNames` are the other runners' names. */
export function validateDraft(draft: RunnerDraft, otherNames: string[]): Partial<Record<DraftField, string>> {
  const errors: Partial<Record<DraftField, string>> = {}
  const name = draft.name.trim()
  if (name === '') errors.name = 'Give the runner a name.'
  else if (otherNames.some((other) => other.trim().toLowerCase() === name.toLowerCase())) errors.name = 'Another runner has this name.'
  else if (!NAME_PATTERN.test(draft.name)) errors.name = 'Use letters, digits, spaces, dots, dashes or underscores, up to 64 characters.'
  if (draft.type === 'api') {
    if (draft.base_url.trim() === '') errors.base_url = 'Give the endpoint, for example https://openrouter.ai/api/v1.'
    else if (!isHttpUrl(draft.base_url)) errors.base_url = 'The endpoint must start with http:// or https://.'
  }
  const parallel = Number(draft.max_concurrency)
  if (draft.max_concurrency.trim() === '' || !Number.isInteger(parallel) || parallel < 1 || parallel > 8) errors.max_concurrency = 'Parallel must be a whole number from 1 to 8.'
  const timeout = Number(draft.timeout_s)
  if (draft.timeout_s.trim() === '' || !Number.isFinite(timeout) || timeout <= 0) errors.timeout_s = 'Timeout must be more than 0 seconds.'
  const lines = Number(draft.chunk_size)
  if (draft.chunk_size.trim() === '' || !Number.isInteger(lines) || lines < 1 || lines > 100) errors.chunk_size = 'Lines per call must be 1 to 100.'
  return errors
}

/** The draft as the config to send; run `validateDraft` first. `saved` is the runner as the server holds it, if any. */
export function toUpdate(draft: RunnerDraft, saved: RunnerView | null): RunnerUpdate {
  const common = {
    name: draft.name, model: draft.model,
    max_concurrency: Number(draft.max_concurrency), chunk_size: Number(draft.chunk_size), timeout_s: Number(draft.timeout_s),
    ...(saved && saved.name !== draft.name ? { previous_name: saved.name } : {}),
  }
  // An agy runner has no endpoint; its json_mode and reasoning are placeholders the backend ignores, and it never batches.
  if (draft.type === 'codex') {
    return { ...common, type: 'codex', base_url: null, json_mode: true, structured_output: false, reasoning: draft.reasoning, batch: false }
  }
  return draft.type === 'agy'
    ? { ...common, type: 'agy', base_url: null, json_mode: true, structured_output: false, reasoning: 'default', batch: false }
    : { ...common, type: 'api', base_url: draft.base_url, json_mode: draft.json_mode, structured_output: draft.json_mode && draft.structured_output, reasoning: draft.reasoning, batch: draft.batch }
}

/** A saved runner sent back unchanged. */
export function viewToUpdate(view: RunnerView): RunnerUpdate {
  const { has_key: _hasKey, ...config } = view
  return config
}

/** The labels of the slots that name this runner, in `STAGE_LABELS` order. An empty slot names nothing. */
export function usedBy(name: string, stageRunners: Record<string, string>): string[] {
  if (name === '') return []
  return STAGE_LABELS.filter(([key]) => stageRunners[key] === name).map(([, label]) => label)
}

/** The URL's host, or the raw text when it does not parse or has no host (`localhost:1234/v1` reads as a scheme). */
export function hostOf(url: string): string {
  try {
    return new URL(url).host || url
  } catch {
    return url
  }
}

export type RunnerSortKey = 'saved' | 'name' | 'model' | 'parallel' | 'lines' | 'timeout' | 'used'

export const RUNNER_SORTS: readonly (readonly [RunnerSortKey, string])[] = [
  ['saved', 'Saved order'], ['name', 'Name'], ['model', 'Model'], ['parallel', 'Parallel'], ['lines', 'Lines'], ['timeout', 'Timeout'], ['used', 'Used by'],
]

/** The direction a sort takes first: text A to Z, numbers and Used by largest first. */
export function runnerNaturalDir(key: RunnerSortKey): SortDir {
  return key === 'saved' || key === 'name' || key === 'model' ? 'asc' : 'desc'
}

const text = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' })

/** A sorted copy; Saved order ignores `dir`, and ties keep the list order in both directions. */
export function sortRunners(runners: RunnerView[], key: RunnerSortKey, dir: SortDir, stageRunners: Record<string, string>): RunnerView[] {
  if (key === 'saved') return [...runners]
  const ascending: Record<Exclude<RunnerSortKey, 'saved'>, (a: RunnerView, b: RunnerView) => number> = {
    name: (a, b) => text(a.name, b.name),
    model: (a, b) => text(a.model, b.model),
    parallel: (a, b) => a.max_concurrency - b.max_concurrency,
    lines: (a, b) => a.chunk_size - b.chunk_size,
    timeout: (a, b) => a.timeout_s - b.timeout_s,
    used: (a, b) => usedBy(a.name, stageRunners).length - usedBy(b.name, stageRunners).length,
  }
  const sign = dir === 'asc' ? 1 : -1
  return [...runners].sort((a, b) => sign * ascending[key](a, b))
}
