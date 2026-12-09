import type { AuditProposal, EntryFlag, GlossaryOut, GlossaryProposal, LiveGlossary, PendingForm, ProposalStatus } from '../../types'
import {
  buildGlossaryRows, filterGlossaryRows, isPersonProposal, overlappingEntry, rowPill, rowSubline,
  type GlossarySources,
} from './glossaryRows'

const empty: GlossarySources = { entries: [], proposals: [], forms: [], flags: [], audit: [] }

const entry = (id: number, source = '叔母さん', target = 'Auntie Mio'): GlossaryOut => ({
  id, source_term: source, target_term: target, category: 'concept', notes: '', kind: 'fixed', forms: [], note_count: 0,
  character_id: null, owner_ids: [], name_kind: null, name_part: null, mismatch: false,
})
const liveOf = (e: GlossaryOut): NonNullable<LiveGlossary['entry']> => ({
  id: e.id, source_term: e.source_term, target_term: e.target_term, category: e.category, notes: e.notes, kind: e.kind, forms: [],
})
const proposal = (
  id: number, key: string, status: ProposalStatus, payload: Partial<GlossaryProposal['payload']> = {},
): GlossaryProposal => ({
  id, kind: 'glossary', key, status, note: null, samples: [],
  created_at: '2026-12-01T00:00:00Z', decided_at: null,
  payload: {
    english: 'Aunt', category: 'concept', entry_note: '', kind: 'fixed', marker: '',
    evidence: { form_lines: 0, term_lines: 0 }, sample_line_ids: [], ...payload,
  },
})
const form = (id: number, entryId: number, origin = 'fluency', created_at = '2026-12-02T00:00:00Z'): PendingForm => ({
  id, entry_id: entryId, source_term: '叔母さん', main_form: 'Auntie Mio', text: 'Auntie Mio', when_note: '',
  status: 'pending', origin, line_id: null, reason: null, draft_note: null, created_at,
})
const flag = (id: number, entryId: number, created_at = '2026-12-03T00:00:00Z'): EntryFlag => ({
  id, entry_id: entryId, source_term: '叔母さん', main_form: 'Auntie Mio', text: 'Auntie', reason: 'r', line_id: null, created_at,
})

test('one entry with a new form and a flag has two waiting rows that both name it', () => {
  const rows = buildGlossaryRows({ ...empty, entries: [entry(1)], forms: [form(92, 1)], flags: [flag(93, 1)] })
  expect(rows.waiting.map((r) => r.id)).toEqual(['f92', 'x93'])
  expect(rows.waiting.map((r) => (r.kind === 'form' || r.kind === 'flag') && r.entryId)).toEqual([1, 1])
})
test('a renamed entry finds its accepted proposal through live.entry.id', () => {
  const p = proposal(5, '叔母', 'accepted', { live: { state: 'edited', entry: { ...liveOf(entry(1)) } } })
  const row = buildGlossaryRows({ ...empty, entries: [entry(1, '叔母さん')], proposals: [p] }).live[0]
  expect(row.kind === 'entry' && row.origin).toEqual({ by: 'reference', proposal: p, edited: true })
})
test('search matches halfwidth against fullwidth and English in any case', () => {
  const rows = buildGlossaryRows({ ...empty, entries: [entry(1, 'ＡＢＣ', 'Cat Cafe')] })
  expect(filterGlossaryRows(rows, 'all', 'abc').live).toHaveLength(1)
  expect(filterGlossaryRows(rows, 'all', 'CAFE').live).toHaveLength(1)
})
test('live entries are listed newest first; All leaves rejected out', () => {
  const rows = buildGlossaryRows({ ...empty, entries: [entry(1), entry(7)], proposals: [proposal(3, 'x', 'rejected')] })
  expect(rows.live.map((r) => r.id)).toEqual(['e7', 'e1'])
  expect(filterGlossaryRows(rows, 'all', '').rejected).toEqual([])
  expect(filterGlossaryRows(rows, 'rejected', '').rejected.map((r) => r.id)).toEqual(['p3'])
})
test('pill: edited wins over flexible; a form subline names its stage', () => {
  const p = proposal(5, '叔母', 'accepted', { live: { state: 'edited', entry: liveOf(entry(1)) } })
  const rows = buildGlossaryRows({ ...empty, entries: [{ ...entry(1), kind: 'flexible' }], proposals: [p], forms: [form(92, 1, 'escalate')] })
  expect(rowPill(rows.live[0])?.label).toBe('Edited since accepted')
  expect(rowSubline(rows.waiting[0])).toBe('Auntie Mio · Escalate')
})
test('overlappingEntry finds a term that holds the key or sits inside it', () => {
  expect(overlappingEntry([entry(1, '飼い主くん')], '飼い主')?.id).toBe(1)
  expect(overlappingEntry([entry(1, '猫')], 'ご主人様')).toBeNull()
})
test('overlappingEntry picks the lowest id among the matches, whatever the order given', () => {
  expect(overlappingEntry([entry(9, '飼い主くん'), entry(4, '飼い主')], '飼い主')?.id).toBe(4)
})

test('waiting rows put proposals first, then forms and flags by date; an audit proposal is an origin when no glossary one is', () => {
  const audit: AuditProposal = {
    id: 8, kind: 'audit', key: '叔母さん', status: 'accepted', note: null, samples: [],
    created_at: '2026-12-01T00:00:00Z', decided_at: null,
    payload: {
      english: 'Auntie Mio', category: 'concept', entry_note: '', kind: 'fixed', suggested: '', decision: 'majority',
      groups: [], not_found: [], term_lines: 0, sample_line_ids: [], live: { state: 'same', entry: liveOf(entry(1)) },
    },
  }
  const rows = buildGlossaryRows({
    ...empty, entries: [entry(1)], audit: [audit],
    proposals: [proposal(2, 'a', 'pending'), proposal(3, 'b', 'flagged')],
    forms: [form(11, 1, 'fluency', '2026-12-05T00:00:00Z'), form(10, 1, 'fluency', '2026-12-04T00:00:00Z')],
    flags: [flag(21, 1, '2026-12-06T00:00:00Z'), flag(20, 1, '2026-12-02T00:00:00Z')],
  })
  expect(rows.waiting.map((r) => r.id)).toEqual(['p2', 'p3', 'f10', 'f11', 'x20', 'x21'])
  expect(rows.waiting.map((r) => rowPill(r)?.label)).toEqual(['Proposed', 'Flagged', 'New form', 'New form', 'Flagged', 'Flagged'])
  const live = rows.live[0]
  expect(live.kind === 'entry' && live.origin).toEqual({ by: 'audit', proposal: audit, edited: false })
  expect(rowPill(live)).toBeNull()
})

test('the Glossary tab leaves out person entries and person proposals of every status', () => {
  const proposals = [
    proposal(1, '瑞花', 'pending', { category: 'person' }), proposal(2, '魔具', 'pending', { category: 'item' }),
    proposal(3, '灯莉', 'flagged', { category: 'person' }), proposal(4, '愛乃亜', 'rejected', { category: 'person' }),
    proposal(5, '雪那', 'rejected', { category: 'item' }),
  ]
  const rows = buildGlossaryRows({
    ...empty, proposals, entries: [entry(1, '灯莉', 'Akari'), entry(2, '香々見島', 'Kagamijima')].map((e) =>
      e.id === 1 ? { ...e, category: 'person' } : { ...e, category: 'location' }),
  })
  expect(rows.live.map((r) => r.japanese)).toEqual(['香々見島'])
  expect(rows.waiting.map((r) => r.id)).toEqual(['p2'])
  expect(rows.rejected.map((r) => r.id)).toEqual(['p5'])
  expect(isPersonProposal(proposals[0])).toBe(true)
  expect(isPersonProposal(proposals[1])).toBe(false)
})
test('a pending form and an entry flag stay on the Waiting list when their entry is a person row', () => {
  const rows = buildGlossaryRows({
    ...empty, entries: [{ ...entry(1, '灯莉', 'Akari'), category: 'person' }], forms: [form(92, 1)], flags: [flag(93, 1)],
  })
  expect(rows.waiting.map((r) => r.id)).toEqual(['f92', 'x93'])
  expect(rows.live).toEqual([])
})
