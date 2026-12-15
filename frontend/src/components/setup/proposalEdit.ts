import type { Proposal, ProposalEdit } from '../../types'

export function initialEdit(item: Proposal): ProposalEdit {
  switch (item.kind) {
    case 'glossary':
      return {
        english: item.payload.english,
        category: item.payload.category,
        entry_note: item.payload.entry_note,
        kind: item.payload.kind,
      }
    case 'character':
      return item.payload.is_new
        ? { name: item.payload.name, style: item.payload.style }
        : { style: item.payload.style }
    case 'style_guide':
      return {
        text: item.payload.text,
      }
    case 'family_name':
      return { family_en: item.payload.family_en }
    case 'identity':
      return { note_a: item.payload.note_a, note_b: item.payload.note_b }
    case 'context':
      return { text: item.payload.text }
  }
}
