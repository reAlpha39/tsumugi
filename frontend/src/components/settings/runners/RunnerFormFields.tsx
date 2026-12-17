import type { ReactNode } from 'react'
import type { Reasoning, RunnerView } from '../../../types'
import { Pill } from '../../common/Pill'
import { fieldLabel, input } from '../fieldStyles'
import { RunnerKeyField } from '../RunnerKeyField'
import { isOpenRouter, type DraftField, type RunnerDraft } from './runnerForm'

const REASONING_HINT = 'Higher levels answer slower; raise the timeout if calls time out.'
const SLOW_LEVELS: Reasoning[] = ['low', 'medium', 'high', 'xhigh', 'max']
const BATCH_LABEL = 'Batch: about half price, answers in minutes to hours. Draft, Review and Fluency; other stages make normal calls.'
const LINES_TITLE = 'How many lines go in one request. Lower it for a small model that drops lines; raise Parallel to keep the speed.'
const BAD_INPUT = input.replace('border-rule', 'border-crimson')

type Errors = Partial<Record<DraftField, string>>

interface FieldProps {
  label: string
  error?: string
  errorId?: string
  hint?: string
  hintId?: string
  className?: string
  children: ReactNode
}

function Field({ label, error, errorId, hint, hintId, className = '', children }: FieldProps) {
  return (
    <div className={`flex min-w-0 flex-col gap-1 ${className}`}>
      <label className="flex flex-col gap-1">
        <span className={fieldLabel}>{label}</span>
        {children}
      </label>
      {hint && <p id={hintId} className="text-meta text-muted">{hint}</p>}
      {error && <p id={errorId} className="text-meta text-crimson">{error}</p>}
    </div>
  )
}

interface RunnerFormFieldsProps {
  draft: RunnerDraft
  errors: Errors
  saved: RunnerView | null
  busy: boolean
  usedBy: string[]
  nameRef: React.Ref<HTMLInputElement>
  onChange: (patch: Partial<RunnerDraft>) => void
  onKind: (type: RunnerDraft['type']) => void
  onClearKey: () => Promise<void>
}

/** Every field of a runner's popup, with the errors under the fields they belong to. */
export function RunnerFormFields({ draft, errors, saved, busy, usedBy, nameRef, onChange, onKind, onClearKey }: RunnerFormFieldsProps) {
  const isApi = draft.type === 'api'
  const modelHint = draft.type === 'agy' ? 'Copy the model id from the output of agy models.'
    : draft.type === 'codex' ? 'The Codex model id, for example gpt-6-luna.' : undefined
  const slow = SLOW_LEVELS.includes(draft.reasoning)
  const reasoningField = (
    <Field label="Reasoning">
      <select
        className={input}
        disabled={busy}
        aria-describedby={slow ? 'runner-reasoning-hint' : undefined}
        value={draft.reasoning}
        onChange={(e) => onChange({ reasoning: e.target.value as Reasoning })}
      >
        <option value="default">Default</option>
        <option value="off">Off</option>
        <option value="low">Low</option>
        <option value="medium">Medium</option>
        <option value="high">High</option>
        <option value="xhigh">Extra high</option>
        <option value="max">Max</option>
      </select>
    </Field>
  )
  // An invalid field shows its message under it, read through aria-describedby.
  const bad = (field: DraftField) => ({
    id: `runner-${field}`,
    'aria-invalid': errors[field] ? (true as const) : undefined,
    'aria-describedby': errors[field] ? `runner-${field}-error` : undefined,
    className: errors[field] ? BAD_INPUT : input,
    disabled: busy,
  })
  const msg = (field: DraftField) => ({ error: errors[field], errorId: `runner-${field}-error` })

  return (
    <>
      <div className="grid grid-cols-[minmax(0,1fr)_112px] gap-3 max-[720px]:grid-cols-1">
        <Field label="Name" {...msg('name')}>
          <input ref={nameRef} {...bad('name')} value={draft.name} onChange={(e) => onChange({ name: e.target.value })} />
        </Field>
        <Field label="Kind">
          <select className={input} disabled={busy} value={draft.type} onChange={(e) => onKind(e.target.value as RunnerDraft['type'])}>
            <option value="api">API</option>
            <option value="agy">AGY</option>
            <option value="codex">Codex CLI</option>
          </select>
        </Field>
      </div>

      <Field label="Model" hint={modelHint} hintId="runner-model-hint">
        <input
          className={input}
          disabled={busy}
          aria-describedby={modelHint ? 'runner-model-hint' : undefined}
          value={draft.model}
          onChange={(e) => onChange({ model: e.target.value })}
        />
      </Field>

      <div className="grid grid-cols-3 gap-3">
        <Field label="Parallel" {...msg('max_concurrency')}>
          <input type="number" {...bad('max_concurrency')} value={draft.max_concurrency} onChange={(e) => onChange({ max_concurrency: e.target.value })} />
        </Field>
        <Field label="Lines per call" {...msg('chunk_size')}>
          <input type="number" min={1} max={100} title={LINES_TITLE} {...bad('chunk_size')} value={draft.chunk_size} onChange={(e) => onChange({ chunk_size: e.target.value })} />
        </Field>
        <Field label="Timeout (s)" {...msg('timeout_s')}>
          <input type="number" {...bad('timeout_s')} value={draft.timeout_s} onChange={(e) => onChange({ timeout_s: e.target.value })} />
        </Field>
      </div>

      {draft.type === 'codex' && (
        <>
          <div className="w-32 max-[720px]:w-full">{reasoningField}</div>
          {slow && <p id="runner-reasoning-hint" className="text-meta text-muted">{REASONING_HINT}</p>}
        </>
      )}

      {isApi && (
        <>
          <div className="grid grid-cols-[minmax(0,1fr)_128px] gap-3 max-[720px]:grid-cols-1">
            <Field label="Endpoint" {...msg('base_url')}>
              <input
                {...bad('base_url')}
                value={draft.base_url}
                onChange={(e) => {
                  const base_url = e.target.value
                  // The box is hidden off OpenRouter, so a leftover tick would be saved unseen.
                  onChange(isOpenRouter(base_url) ? { base_url } : { base_url, batch: false })
                }}
              />
            </Field>
            {reasoningField}
          </div>
          {slow && <p id="runner-reasoning-hint" className="text-meta text-muted">{REASONING_HINT}</p>}

          <div>
            <label className="flex items-center gap-2">
              <input type="checkbox" disabled={busy} checked={draft.json_mode} onChange={(e) => onChange({ json_mode: e.target.checked })} />
              <span>JSON mode</span>
            </label>
            <p className="pl-6 text-meta text-muted">Asks for a JSON reply. Turn it off if replies fail or come back short.</p>
          </div>
          <div>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={draft.json_mode && draft.structured_output}
                disabled={busy || !draft.json_mode}
                onChange={(e) => onChange({ structured_output: e.target.checked })}
              />
              <span>Structured output</span>
            </label>
            <p className="pl-6 text-meta text-muted">Sends each reply's shape as a schema. Turn it off if the provider refuses it.</p>
          </div>

          <div className="flex flex-col gap-1">
            <span className={fieldLabel}>API key</span>
            <RunnerKeyField
              row={{ ...draft, saved }}
              busy={busy}
              onKeyChange={(key) => onChange({ key, keyError: null })}
              onReplace={() => onChange({ replacing: true })}
              onClear={onClearKey}
            />
          </div>

          {isOpenRouter(draft.base_url) && (
            <label className="flex items-center gap-2">
              <input type="checkbox" disabled={busy} checked={draft.batch} onChange={(e) => onChange({ batch: e.target.checked })} />
              <span>{BATCH_LABEL}</span>
            </label>
          )}
        </>
      )}

      {usedBy.length > 0 && (
        <div className="flex flex-wrap items-center gap-1">
          <span className={fieldLabel}>Used by</span>
          {usedBy.map((label) => <Pill key={label} tone="indigo">{label}</Pill>)}
        </div>
      )}
    </>
  )
}
