import type { AuditProposal, EntryFlag, GlossaryOut, GlossaryProposal, PendingForm } from '../../types'
import { fold } from './fold'

export type RowId = `e${number}` | `p${number}` | `f${number}` | `x${number}`
export type EntryOrigin = { by: 'reference' | 'audit'; proposal: GlossaryProposal | AuditProposal; edited: boolean }
export type GlossaryRow =
  | { id: `p${number}`; kind: 'proposal'; proposal: GlossaryProposal; japanese: string; english: string } // pending, flagged or rejected
  | { id: `f${number}`; kind: 'form'; form: PendingForm; entryId: number; japanese: string; english: string }
  | { id: `x${number}`; kind: 'flag'; flag: EntryFlag; entryId: number; japanese: string; english: string }
  | { id: `e${number}`; kind: 'entry'; entry: GlossaryOut; origin: EntryOrigin | null; japanese: string; english: string }
export interface GlossarySources {
  entries: GlossaryOut[]
  proposals: GlossaryProposal[]
  forms: PendingForm[]
  flags: EntryFlag[]
  audit: AuditProposal[]
}
export interface GlossaryRows { waiting: GlossaryRow[]; live: GlossaryRow[]; rejected: GlossaryRow[] }
export type GlossaryFilter = 'all' | 'waiting' | 'flexible' | 'edited' | 'rejected'

export const isPersonProposal = (p: GlossaryProposal): boolean => p.payload.category === 'person'

const byCreated = <T extends { created_at: string }>(items: T[]): T[] =>
  [...items].sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at))

/** The accepted proposal that made an entry, found through `live.entry.id` so a rename does not lose it. */
function originOf(entry: GlossaryOut, proposals: GlossaryProposal[], audit: AuditProposal[]): EntryOrigin | null {
  const made = <T extends GlossaryProposal | AuditProposal>(list: T[]): T | undefined =>
    list.filter((p) => p.status === 'accepted' && p.payload.live?.entry?.id === entry.id).sort((a, b) => b.id - a.id)[0]
  const g = made(proposals)
  if (g) return { by: 'reference', proposal: g, edited: g.payload.live?.state === 'edited' }
  const a = made(audit)
  return a ? { by: 'audit', proposal: a, edited: a.payload.live?.state === 'edited' } : null
}

export function buildGlossaryRows(src: GlossarySources): GlossaryRows {
  const proposalRow = (proposal: GlossaryProposal): GlossaryRow =>
    ({ id: `p${proposal.id}`, kind: 'proposal', proposal, japanese: proposal.key, english: proposal.payload.english })
  const waiting: GlossaryRow[] = [
    ...src.proposals.filter((p) => (p.status === 'pending' || p.status === 'flagged') && !isPersonProposal(p)).map(proposalRow),
    ...byCreated(src.forms).map((form): GlossaryRow =>
      ({ id: `f${form.id}`, kind: 'form', form, entryId: form.entry_id, japanese: form.source_term, english: form.text })),
    ...byCreated(src.flags).map((flag): GlossaryRow =>
      ({ id: `x${flag.id}`, kind: 'flag', flag, entryId: flag.entry_id, japanese: flag.source_term, english: flag.text })),
  ]
  const live = src.entries.filter((e) => e.category !== 'person').sort((a, b) => b.id - a.id).map((entry): GlossaryRow => ({
    id: `e${entry.id}`, kind: 'entry', entry, origin: originOf(entry, src.proposals, src.audit),
    japanese: entry.source_term, english: entry.target_term,
  }))
  const rejected = src.proposals.filter((p) => p.status === 'rejected' && !isPersonProposal(p)).map(proposalRow)
  return { waiting, live, rejected }
}

function matches(row: GlossaryRow, needle: string): boolean {
  const forms = row.kind === 'entry' ? row.entry.forms.map((f) => f.text) : []
  return [row.japanese, row.english, ...forms].some((t) => fold(t).includes(needle))
}

export function filterGlossaryRows(rows: GlossaryRows, filter: GlossaryFilter, query: string): GlossaryRows {
  const needle = fold(query.trim())
  const search = (list: GlossaryRow[]) => (needle ? list.filter((r) => matches(r, needle)) : list)
  const liveKept = (r: GlossaryRow) =>
    filter === 'all' || (filter === 'flexible' && r.kind === 'entry' && r.entry.kind === 'flexible') ||
    (filter === 'edited' && r.kind === 'entry' && !!r.origin?.edited)
  return {
    waiting: filter === 'all' || filter === 'waiting' ? search(rows.waiting) : [],
    live: search(rows.live.filter(liveKept)),
    rejected: filter === 'rejected' ? search(rows.rejected) : [],
  }
}

export function rowPill(row: GlossaryRow): { label: string; tone: 'ochre' | 'crimson' | 'indigo' | 'neutral' } | null {
  switch (row.kind) {
    case 'proposal':
      if (row.proposal.status === 'flagged') return { label: 'Flagged', tone: 'crimson' }
      if (row.proposal.status === 'rejected') return { label: 'Rejected', tone: 'neutral' }
      return { label: 'Proposed', tone: 'ochre' }
    case 'form': return { label: 'New form', tone: 'ochre' }
    case 'flag': return { label: 'Flagged', tone: 'crimson' }
    case 'entry':
      if (row.origin?.edited) return { label: 'Edited since accepted', tone: 'indigo' }
      return row.entry.kind === 'flexible' ? { label: 'Flexible', tone: 'neutral' } : null
  }
}

export const stageName = (origin: string) => origin.charAt(0).toUpperCase() + origin.slice(1)

export function rowSubline(row: GlossaryRow): string {
  switch (row.kind) {
    case 'proposal': return `${row.english} · Reference`
    case 'form': return `${row.form.text} · ${stageName(row.form.origin)}`
    case 'flag': return `${row.flag.text} · Judge`
    case 'entry':
      return [row.entry.target_term, ...row.entry.forms.filter((f) => f.status === 'listed').map((f) => f.text)].join(' · ')
  }
}

export function findRow(rows: GlossaryRows, id: string | null): GlossaryRow | null {
  if (!id) return null
  return [...rows.waiting, ...rows.live, ...rows.rejected].find((r) => r.id === id) ?? null
}

/** The live entry with the lowest id whose Japanese holds the key or sits inside it (the backend's order). */
export function overlappingEntry(entries: GlossaryOut[], key: string): GlossaryOut | null {
  const hits = entries.filter((e) => e.source_term && key && (e.source_term.includes(key) || key.includes(e.source_term)))
  return hits.reduce<GlossaryOut | null>((low, e) => (low && low.id < e.id ? low : e), null)
}
