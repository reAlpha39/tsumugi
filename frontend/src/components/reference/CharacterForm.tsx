import { useState, type JSX } from 'react'
import type { CharacterBody, CharacterOut, RowUpdate } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { addAlias, GENDERS, toBody, type Draft } from '../settings/characters/characterDraft'
import { control, fieldLabel, input, textarea } from '../settings/fieldStyles'
import { useBaseline, useReportDirty } from '../settings/useDirty'
import { joinName } from './characterRows'
import { JaName } from './JaName'
import { TagChips } from './TagChips'

export type FormMode = 'edit' | 'accept' | 'new'

export interface CharacterFormProps {
  mode: FormMode
  initial: CharacterBody // prefilled fields; the tab builds it per mode
  tagOf?: { tag: string; characters: CharacterOut[]; onAddTag: (characterId: number) => void } // new from a tag only
  busy: boolean
  error: string | null
  /** `updateRows` only follows an owner's pick on the update list. */
  onSave: (body: CharacterBody, updateRows?: number[]) => void
  /** Edit only: the glossary rows a rename of these two names would change. */
  rowUpdates?: (family: string, given: string) => Promise<RowUpdate[]>
  onCancel: () => void
  onDirtyChange: (dirty: boolean) => void
}

const SAVE_LABEL: Record<FormMode, string> = { edit: 'Save', accept: 'Accept', new: 'Add character' }
const GENDER_CHOICES: readonly string[] = ['', ...GENDERS]
const span = 'col-span-full'

/** The draft is state seeded once from `initial`, so a poll's re-read never resets it; the parent keys this per item and mode. */
export function CharacterForm({ mode, initial, tagOf, busy, error, onSave, rowUpdates, onCancel, onDirtyChange }: CharacterFormProps): JSX.Element {
  const [draft, setDraft] = useState<Draft>(() => ({ ...initial, aliases: [...initial.aliases], aliasInput: '' }))
  const [chosen, setChosen] = useState('')
  const [updates, setUpdates] = useState<RowUpdate[] | null>(null)
  const [ticked, setTicked] = useState<ReadonlySet<number>>(new Set())
  const [checking, setChecking] = useState(false)
  const [previewError, setPreviewError] = useState<string | null>(null)
  const { dirty } = useBaseline(draft)
  useReportDirty(dirty, onDirtyChange)
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((d) => ({ ...d, [key]: value }))

  const name = draft.name_jp.trim()
  const english = joinName(draft.family_en, draft.given_en)
  // An alias equal to the Japanese name is the fixed chip; it comes back as an alias if the name changes.
  const shown = draft.aliases.filter((a) => a !== name)

  const commitTag = () => {
    const text = draft.aliasInput.trim()
    setDraft((d) => ({ ...d, aliases: text === name ? d.aliases : addAlias(d.aliases, text), aliasInput: '' }))
  }
  const send = (rows?: number[]) => {
    const body = toBody(draft)
    const clean = { ...body, aliases: body.aliases.filter((a) => a !== name) }
    if (rows) onSave(clean, rows)
    else onSave(clean)
  }
  const renamed = mode === 'edit' && rowUpdates !== undefined && (draft.family_en !== initial.family_en || draft.given_en !== initial.given_en)
  const save = async () => {
    if (updates) return send([...ticked])
    if (!renamed) return send()
    setChecking(true)
    setPreviewError(null)
    try {
      const rows = await rowUpdates(draft.family_en, draft.given_en)
      if (rows.length === 0) return send()
      setTicked(new Set(rows.filter((r) => r.ticked).map((r) => r.entry_id)))
      setUpdates(rows)
    } catch (err) {
      setPreviewError(detailMessage(err, 'Could not read the names to update.'))
    } finally {
      setChecking(false)
    }
  }
  const toggle = (id: number) => setTicked((t) => new Set(t.has(id) ? [...t].filter((x) => x !== id) : [...t, id]))
  const cancel = () => {
    if (!updates) return onCancel()
    setUpdates(null)
  }

  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <h2 className="grid min-w-0 gap-y-1 text-[20px] font-semibold leading-[1.3] text-ink [overflow-wrap:anywhere]">
          <span className="flex flex-col"><span className={`${fieldLabel} font-normal`}>Japanese</span>{name ? <JaName text={name} /> : <span className="text-muted">none</span>}</span>
          <span className="flex flex-col"><span className={`${fieldLabel} font-normal`}>English</span>{english ? <span>{english}</span> : <span className="text-muted">none</span>}</span>
        </h2>
        <div className="flex shrink-0 gap-2">
          <button type="button" onClick={() => void save()} disabled={busy || checking || !name} className={primaryButton}>{SAVE_LABEL[mode]}</button>
          <button type="button" onClick={cancel} className={secondaryButton}>Cancel</button>
        </div>
      </div>
      {(error ?? previewError) && <p role="alert" className="mt-3 text-body text-crimson">{error ?? previewError}</p>}
      {tagOf && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-body text-ink">
          <span>Or add</span>
          <span className="rounded-pill border border-rule bg-paper px-2 py-0.5 font-mono text-meta" lang="ja">{tagOf.tag}</span>
          <span>as a speaker tag of</span>
          <select aria-label="Choose a character" className={control} value={chosen} onChange={(e) => setChosen(e.target.value)}>
            <option value="" />
            {tagOf.characters.map((c) => <option key={c.id} value={c.id}>{`${c.name_jp} ${c.name_en}`.trim()}</option>)}
          </select>
          <button type="button" disabled={!chosen} onClick={() => tagOf.onAddTag(Number(chosen))} className={secondaryButton}>Add tag</button>
        </div>
      )}
      {updates ? (
        <fieldset className="mt-4 min-w-0">
          <legend className={fieldLabel}>Also update these names</legend>
          <ul className="mt-2">
            {updates.map((u) => (
              <li key={u.entry_id} className="border-t border-rule py-2 first:border-t-0">
                <label className="flex flex-wrap items-center gap-x-3 gap-y-1 text-body text-ink">
                  <input type="checkbox" checked={ticked.has(u.entry_id)} onChange={() => toggle(u.entry_id)} />
                  <span className="min-w-0 [overflow-wrap:anywhere]"><JaName text={u.source_term} /> {u.old} → {u.new}</span>
                  {u.owners > 1 && <span className="text-meta text-muted">{`used by ${u.owners} characters`}</span>}
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
      ) : (
      <div className="mt-4 grid grid-cols-2 gap-3 min-[1180px]:grid-cols-3 max-[720px]:grid-cols-1">
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Japanese name
          <input lang="ja" className={input} value={draft.name_jp} onChange={(e) => set('name_jp', e.target.value)} />
        </label>
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Family name
          <input className={input} value={draft.family_en} onChange={(e) => set('family_en', e.target.value)} />
        </label>
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Given name
          <input className={input} value={draft.given_en} onChange={(e) => set('given_en', e.target.value)} />
        </label>
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Name box
          <input
            className={input} value={draft.speaker_en} placeholder={draft.given_en.trim() || english}
            onChange={(e) => set('speaker_en', e.target.value)}
          />
        </label>
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Gender
          <select className={`${control} w-full`} value={draft.gender} onChange={(e) => set('gender', e.target.value)}>
            {GENDER_CHOICES.map((g) => <option key={g} value={g}>{g || 'Not set'}</option>)}
          </select>
        </label>
        <div className={`flex flex-col gap-1 ${fieldLabel}`}>Speaker tags
          <TagChips
            name={name} aliases={shown} input={draft.aliasInput} onInput={(t) => set('aliasInput', t)} onAdd={commitTag}
            onRemove={(tag) => set('aliases', draft.aliases.filter((a) => a !== tag))}
          />
        </div>
        <label className={`${span} flex flex-col gap-1 ${fieldLabel}`}>Speaking style
          <textarea rows={3} className={textarea} value={draft.personality_prompt} onChange={(e) => set('personality_prompt', e.target.value)} />
        </label>
        <label className={`${span} flex flex-col gap-1 ${fieldLabel}`}>Notes
          <textarea rows={3} className={textarea} value={draft.notes} onChange={(e) => set('notes', e.target.value)} />
        </label>
      </div>
      )}
    </div>
  )
}
