import type { AuditProposal, EntryFlag, GlossaryForm, GlossaryOut, GlossaryProposal, PendingForm } from '../../types'
import type { EntryOrigin } from './glossaryRows'

export const entry = (over: Partial<GlossaryOut> = {}): GlossaryOut => ({
  id: 7, source_term: '常連さん', target_term: 'regular', category: 'concept', notes: '', kind: 'fixed', forms: [], note_count: 0,
  character_id: null, owner_ids: [], name_kind: null, name_part: null, mismatch: false, ...over,
})
export const listed = (id: number, text: string, over: Partial<GlossaryForm> = {}): GlossaryForm => ({
  id, text, when_note: '', status: 'listed', origin: 'owner', line_id: null, reason: null, draft_note: null,
  created_at: '2026-12-01T00:00:00Z', ...over,
})
export const pendingForm = (id: number, text: string, over: Partial<PendingForm> = {}): PendingForm => ({
  ...listed(id, text, { status: 'pending', origin: 'fluency', line_id: 40, draft_note: 'He is teasing' }),
  entry_id: 7, source_term: '常連さん', main_form: 'regular', ...over,
})
export const flag = (id: number, text: string, over: Partial<EntryFlag> = {}): EntryFlag => ({
  id, entry_id: 7, source_term: '常連さん', main_form: 'regular', text, reason: 'Not the same person', line_id: 51,
  created_at: '2026-12-02T00:00:00Z', ...over,
})
export const accepted = (over: Partial<GlossaryProposal> = {}): GlossaryProposal => ({
  id: 3, kind: 'glossary', key: '常連さん', status: 'accepted', note: 'Appears in every cafe scene', samples: [],
  created_at: '2026-11-20T00:00:00Z', decided_at: '2026-11-21T00:00:00Z',
  payload: {
    english: 'regular', category: 'concept', entry_note: '', kind: 'fixed', marker: '',
    evidence: { form_lines: 0, term_lines: 0 }, sample_line_ids: [],
  },
  ...over,
})
export const audited = (accepted_by: 'audit' | 'judge'): AuditProposal => ({
  id: 9, kind: 'audit', key: '常連さん', status: 'accepted', note: null, samples: [],
  created_at: '2026-11-22T00:00:00Z', decided_at: '2026-11-22T00:00:00Z',
  payload: {
    english: 'regular', category: 'concept', entry_note: '', kind: 'fixed', suggested: 'regular', decision: 'accept', groups: [],
    not_found: [], term_lines: 0, sample_line_ids: [], accepted_by,
  },
}) as unknown as AuditProposal
export const origin = (over: Partial<EntryOrigin> = {}): EntryOrigin => ({ by: 'reference', proposal: accepted(), edited: false, ...over })
