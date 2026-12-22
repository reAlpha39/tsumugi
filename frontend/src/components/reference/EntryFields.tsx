import type { JSX, Ref } from 'react'
import type { GlossaryCategory, GlossaryKind } from '../../types'
import { control, fieldLabel, input, textarea } from '../settings/fieldStyles'
import type { EntryDraft } from './entryDraft'

export interface EntryFieldsProps {
  draft: EntryDraft
  onChange: (patch: Partial<EntryDraft>) => void
  showCategory: boolean
  firstRef?: Ref<HTMLInputElement>
}

const CATEGORIES: GlossaryCategory[] = ['location', 'item', 'concept', 'other', 'person']
const KINDS: GlossaryKind[] = ['fixed', 'flexible']

export function EntryFields({ draft, onChange, showCategory, firstRef }: EntryFieldsProps): JSX.Element {
  return (
    <div className="grid grid-cols-2 gap-3 max-[720px]:grid-cols-1">
      <label className={`flex flex-col gap-1 ${fieldLabel}`}>Japanese
        <input ref={firstRef} lang="ja" className={input} value={draft.source_term} onChange={(e) => onChange({ source_term: e.target.value })} />
      </label>
      <label className={`flex flex-col gap-1 ${fieldLabel}`}>English
        <input className={input} value={draft.target_term} onChange={(e) => onChange({ target_term: e.target.value })} />
      </label>
      {showCategory && (
        <label className={`flex flex-col gap-1 ${fieldLabel}`}>Category
          <select className={`${control} w-full`} value={draft.category} onChange={(e) => onChange({ category: e.target.value as GlossaryCategory })}>
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
      )}
      <label className={`flex flex-col gap-1 ${fieldLabel}`}>Kind
        <select className={`${control} w-full`} value={draft.kind} onChange={(e) => onChange({ kind: e.target.value as GlossaryKind })}>
          {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
        </select>
      </label>
      <label className={`col-span-2 flex flex-col gap-1 max-[720px]:col-span-1 ${fieldLabel}`}>Note
        <textarea rows={3} className={textarea} value={draft.notes} onChange={(e) => onChange({ notes: e.target.value })} />
      </label>
      <label className={`col-span-2 flex flex-col gap-1 max-[720px]:col-span-1 ${fieldLabel}`}>Excluded phrases
        <input
          lang="ja" className={input} value={draft.excluded} onChange={(e) => onChange({ excluded: e.target.value })}
          placeholder="Longer phrases this term must not match, comma-separated"
        />
      </label>
    </div>
  )
}
