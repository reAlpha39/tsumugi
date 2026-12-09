import { useState, type JSX } from 'react'
import type { GlossaryBody, GlossaryCategory, GlossaryKind, GlossaryOut } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { control, fieldLabel, input, textarea } from '../settings/fieldStyles'
import { GlossaryForms } from '../settings/GlossaryForms'
import { useBaseline, useReportDirty } from '../settings/useDirty'
import { JaName } from './JaName'

export interface EntryEditProps {
  slug: string
  entry: GlossaryOut | null // null: a new term
  busy: boolean
  error: string | null
  onSave: (body: GlossaryBody) => void
  onCancel: () => void
  onFormsChanged: () => void
  onDirtyChange: (dirty: boolean) => void
}

const CATEGORIES: GlossaryCategory[] = ['location', 'item', 'concept', 'other', 'person']
const KINDS: GlossaryKind[] = ['fixed', 'flexible']

/** Split on commas and line breaks, trim, drop empties, dedupe. */
// oxlint-disable-next-line react/only-export-components
export const exclusionsOf = (text: string): string[] => [...new Set(text.split(/[,\n]/).map((p) => p.trim()).filter(Boolean))]

interface Draft {
  source_term: string
  target_term: string
  category: GlossaryCategory
  kind: GlossaryKind
  notes: string
  excluded: string
}

const draftOf = (entry: GlossaryOut | null): Draft => ({
  source_term: entry?.source_term ?? '',
  target_term: entry?.target_term ?? '',
  category: entry?.category ?? 'other',
  kind: entry?.kind ?? 'fixed',
  notes: entry?.notes ?? '',
  excluded: (entry?.source_exclusions ?? []).join(', '),
})

/** The draft is state, so a re-read entry never resets it; the parent keys this by the entry id. */
export function EntryEdit({ slug, entry, busy, error, onSave, onCancel, onFormsChanged, onDirtyChange }: EntryEditProps): JSX.Element {
  const [draft, setDraft] = useState(() => draftOf(entry))
  const [formsDirty, setFormsDirty] = useState(false)
  const { dirty } = useBaseline(draft)
  useReportDirty(dirty || formsDirty, onDirtyChange)
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((d) => ({ ...d, [key]: value }))

  const save = () => {
    const { excluded, ...fields } = draft
    onSave({ ...fields, source_exclusions: exclusionsOf(excluded) })
  }

  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <h2 className="min-w-0 text-[20px] font-semibold leading-[1.3] text-ink [overflow-wrap:anywhere]">
          {entry ? <JaName text={entry.source_term} /> : 'New term'}
        </h2>
        <div className="flex shrink-0 gap-2">
          <button type="button" onClick={onCancel} className={secondaryButton}>Cancel</button>
          <button type="button" onClick={save} disabled={busy} className={primaryButton}>Save entry</button>
        </div>
      </div>
      {error && <p role="alert" className="mt-3 text-body text-crimson">{error}</p>}
      <div className="mt-4 grid grid-cols-2 gap-3 max-[720px]:grid-cols-1">
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Japanese
          <input lang="ja" className={input} value={draft.source_term} onChange={(e) => set('source_term', e.target.value)} />
        </label>
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>English
          <input className={input} value={draft.target_term} onChange={(e) => set('target_term', e.target.value)} />
        </label>
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Category
          <select className={`${control} w-full`} value={draft.category} onChange={(e) => set('category', e.target.value as GlossaryCategory)}>
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Kind
          <select className={`${control} w-full`} value={draft.kind} onChange={(e) => set('kind', e.target.value as GlossaryKind)}>
            {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </label>
        <label className={`col-span-2 flex flex-col gap-1 max-[720px]:col-span-1 ${fieldLabel}`}>Note
          <textarea rows={3} className={textarea} value={draft.notes} onChange={(e) => set('notes', e.target.value)} />
        </label>
        <label className={`col-span-2 flex flex-col gap-1 max-[720px]:col-span-1 ${fieldLabel}`}>Excluded phrases
          <input
            lang="ja" className={input} value={draft.excluded} onChange={(e) => set('excluded', e.target.value)}
            placeholder="Longer phrases this term must not match, comma-separated"
          />
        </label>
      </div>
      {entry && entry.kind === 'flexible' && (
        <GlossaryForms slug={slug} entry={entry} onChanged={onFormsChanged} onDirtyChange={setFormsDirty} />
      )}
    </div>
  )
}
