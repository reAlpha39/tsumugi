import { getAudit, getCharacters, getEntryFlags, getPendingForms, getProposals, getSpeakers } from '../../services/api'
import type { AuditProposal, ContextProposal, GlossaryProposal, Proposal, ProposalKind, ReferenceCounts, StyleGuideProposal } from '../../types'
import { auditPill, buildAuditRows } from './auditRows'
import { buildCharacterRows, characterPill, characterSubline, proposedName, titleOf, type CharacterRow } from './characterRows'
import { buildGlossaryRows, rowPill } from './glossaryRows'
import type { TabKey } from './referenceUrl'
import type { PillTone } from './RefPill'
import { plural } from './runLine'

/** The pages where something can wait. */
export type WaitingPage = Exclude<TabKey, 'routes'>

export interface WaitingRow {
  id: string
  /** The `item` its page opens; null where the page has no items. */
  item: string | null
  first: string
  isJapanese: boolean
  second: string
  pill: { label: string; tone: PillTone } | null
}

export type WaitingReads = Partial<Record<WaitingPage, Promise<WaitingRow[]>>>

const itemRow = (id: string, first: string, second: string, pill: WaitingRow['pill']): WaitingRow =>
  ({ id, item: id, first, isJapanese: true, second, pill })

const proposalsOf = async <K extends ProposalKind>(slug: string, kind: K) =>
  (await getProposals(slug, kind)).items.filter((p): p is Extract<Proposal, { kind: K }> => p.kind === kind)

async function glossaryRows(slug: string, glossary: Promise<GlossaryProposal[]>): Promise<WaitingRow[]> {
  const [proposals, forms, flags] = await Promise.all([glossary, getPendingForms(slug), getEntryFlags(slug)])
  return buildGlossaryRows({ proposals, forms, flags, entries: [], audit: [] }).waiting
    .map((row) => itemRow(row.id, row.japanese, row.english, rowPill(row)))
}

function secondOf(row: CharacterRow): string {
  switch (row.kind) {
    case 'proposal': return proposedName(row)
    case 'personProposal': return row.proposal.payload.english
    case 'familyName': return row.proposal.payload.family_en
    default: return characterSubline(row, false) // a speaker tag and a same person: the number of lines
  }
}

async function characterRows(slug: string, glossary: Promise<GlossaryProposal[]>): Promise<WaitingRow[]> {
  const [glossaryProposals, proposals, familyProposals, identityProposals, speakers, characters] = await Promise.all([
    glossary, proposalsOf(slug, 'character'), proposalsOf(slug, 'family_name'), proposalsOf(slug, 'identity'), getSpeakers(slug), getCharacters(slug),
  ])
  return buildCharacterRows({ characters, proposals, speakers, glossaryProposals, familyProposals, identityProposals, entries: [] }).waiting
    .map((row) => itemRow(row.id, titleOf(row), secondOf(row), characterPill(row)))
}

function guideRow(proposal: ContextProposal | StyleGuideProposal): WaitingRow {
  const { payload } = proposal
  const rule = 'rules' in payload ? payload.rules?.[0] : undefined // rules first: a rolled-back addition keeps an old text
  return {
    id: `p${proposal.id}`,
    item: null,
    first: proposal.kind === 'context' ? 'Context' : 'Style guide',
    isJapanese: false,
    second: rule?.replace(/^- /, '') ?? (payload.text ?? '').trim().split('\n', 1)[0],
    pill: proposal.status === 'flagged' ? { label: 'Flagged', tone: 'crimson' } : { label: 'Proposed', tone: 'ochre' },
  }
}

async function guideRows(slug: string): Promise<WaitingRow[]> {
  const [contexts, additions] = await Promise.all([proposalsOf(slug, 'context'), proposalsOf(slug, 'style_guide')])
  return [...contexts, ...additions].filter((p) => p.status === 'pending' || p.status === 'flagged').map(guideRow)
}

function renderings({ payload: { groups } }: AuditProposal): string {
  const others = groups.length - 1
  return [groups[0]?.spelling, others > 0 && plural(others, 'other rendering', 'other renderings')].filter(Boolean).join(', ')
}

async function auditRows(slug: string): Promise<WaitingRow[]> {
  const [pending, flagged] = await Promise.all([getAudit(slug, 'pending'), getAudit(slug, 'flagged')])
  // The server's order within each status (`_audit_order`).
  const items = [...pending.items, ...flagged.items].sort((a, b) => b.payload.term_lines - a.payload.term_lines || a.id - b.id)
  return buildAuditRows(items).waiting.map(({ id, item }) => itemRow(id, item.key, renderings(item), auditPill(item)))
}

/** One promise per page with something waiting; the others are absent. */
export function loadWaiting(slug: string, counts: ReferenceCounts): WaitingReads {
  // People's names wait on Characters, so both pages need the glossary proposals.
  let shared: Promise<GlossaryProposal[]> | undefined
  const glossary = () => (shared ??= proposalsOf(slug, 'glossary'))
  const reads: WaitingReads = {
    ...(counts.glossary > 0 && { glossary: glossaryRows(slug, glossary()) }),
    ...(counts.characters > 0 && { characters: characterRows(slug, glossary()) }),
    ...(counts.style_guide > 0 && { 'style-guide': guideRows(slug) }),
    ...(counts.audit > 0 && { audit: auditRows(slug) }),
  }
  // Whoever awaits a group sees its failure; one that nobody awaits is not an unhandled rejection.
  Object.values(reads).forEach((rows) => rows.catch(() => undefined))
  return reads
}
