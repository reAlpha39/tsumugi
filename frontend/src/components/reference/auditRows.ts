import type { AuditProposal } from '../../types'
import { fold } from './fold'
import type { PillTone } from './RefPill'

/** Most renderings a flexible entry holds: its main form and three more. */
export const FORM_CAP = 4

export type AuditFilter = 'all' | 'waiting' | 'accepted' | 'declined' | 'rejected'
export interface AuditRow { id: string; item: AuditProposal }
export interface AuditRows { waiting: AuditRow[]; accepted: AuditRow[]; declined: AuditRow[]; rejected: AuditRow[] }

/** Waiting is pending or flagged; each group keeps the server's order. */
export function buildAuditRows(items: AuditProposal[]): AuditRows {
  const rows = (keep: (i: AuditProposal) => boolean): AuditRow[] =>
    items.filter(keep).map((item) => ({ id: `a${item.id}`, item }))
  return {
    waiting: rows((i) => i.status === 'pending' || i.status === 'flagged'),
    accepted: rows((i) => i.status === 'accepted'),
    declined: rows((i) => i.status === 'declined'),
    rejected: rows((i) => i.status === 'rejected'),
  }
}

const matches = (item: AuditProposal, needle: string): boolean =>
  [item.key, item.payload.english, ...item.payload.groups.flatMap((g) => g.spellings)].some((t) => fold(t).includes(needle))

export function filterAuditRows(rows: AuditRows, filter: AuditFilter, query: string): AuditRows {
  const needle = fold(query.trim())
  const keep = (group: AuditFilter, list: AuditRow[]) => {
    if (filter !== 'all' && filter !== group) return []
    return needle ? list.filter((r) => matches(r.item, needle)) : list
  }
  return {
    waiting: keep('waiting', rows.waiting),
    accepted: keep('accepted', rows.accepted),
    declined: keep('declined', rows.declined),
    rejected: keep('rejected', rows.rejected),
  }
}

export function findAuditRow(rows: AuditRows, id: string | null): AuditRow | null {
  if (!id) return null
  return [...rows.waiting, ...rows.accepted, ...rows.declined, ...rows.rejected].find((r) => r.id === id) ?? null
}

/** The server marks an automatic accept `audit` and a judge's `judge`; any other accepted term is the owner's. */
export function acceptedBy(item: AuditProposal): 'automatically' | 'by the judge' | 'by you' {
  const by = item.payload.accepted_by
  return by === 'audit' ? 'automatically' : by === 'judge' ? 'by the judge' : 'by you'
}

export function auditSubline(item: AuditProposal): string {
  if (item.status === 'accepted') return `${item.payload.english} · ${acceptedBy(item)}`
  return item.payload.groups.map((g) => g.spelling).join(' · ')
}

export function auditPill(item: AuditProposal): { label: string; tone: PillTone } | null {
  if (item.status === 'flagged') return { label: 'Flagged', tone: 'crimson' }
  if (item.status === 'accepted' && item.payload.live?.state === 'edited') return { label: 'Edited since accepted', tone: 'indigo' }
  return null
}

/** Why a waiting term waits: the first rule that applies. */
export function waitingReason(item: AuditProposal): string {
  const { rolled_back, not_found, short_forms, decision } = item.payload
  if (rolled_back) return 'Rolled back. The audit will not ask about it again.'
  if (not_found.length > 0 && (decision === 'consistent' || decision === 'majority')) return 'Some lines leave the term out.'
  if (short_forms?.length && decision === 'majority') return 'The other renderings are shorter forms of the main one.'
  if (decision === 'no_majority') return 'No rendering has a clear majority.'
  if (decision === 'not_found') return 'Too many lines leave it out or render it another way.'
  if (decision === 'majority') return 'Most lines agree, but the run did not settle it.'
  return 'Every line agrees, but the run stopped before accepting it.'
}
