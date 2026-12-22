import type { GlossaryBody, GlossaryCategory, GlossaryKind, GlossaryOut } from '../../types'

export interface EntryDraft {
  source_term: string
  target_term: string
  category: GlossaryCategory
  kind: GlossaryKind
  notes: string
  excluded: string
}

export const draftOf = (entry: GlossaryOut | null): EntryDraft => ({
  source_term: entry?.source_term ?? '',
  target_term: entry?.target_term ?? '',
  category: entry?.category ?? 'other',
  kind: entry?.kind ?? 'fixed',
  notes: entry?.notes ?? '',
  excluded: (entry?.source_exclusions ?? []).join(', '),
})

/** Split on commas and line breaks, trim, drop empties, dedupe. */
export const exclusionsOf = (text: string): string[] => [...new Set(text.split(/[,\n]/).map((p) => p.trim()).filter(Boolean))]

/** The create and update body. It never carries `character_id`: linking is its own call. */
export const bodyOf = ({ excluded, ...fields }: EntryDraft): GlossaryBody => ({ ...fields, source_exclusions: exclusionsOf(excluded) })
