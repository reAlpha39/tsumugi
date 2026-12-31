import type { CharacterBody, CharacterOut, CharacterProposal, FamilyNameProposal, GlossaryOut, GlossaryProposal, IdentityProposal, SpeakerOut } from '../../types'
import { fold } from './fold'
import { isPersonProposal } from './glossaryRows'
import { unownedPeople } from './personRows'

export type CharacterRow =
  | { kind: 'character'; id: string; character: CharacterOut } // id `c<id>`
  | { kind: 'proposal'; id: string; proposal: CharacterProposal; character: CharacterOut | null } // id `p<id>`; character = the one holding a style proposal's key
  | { kind: 'tag'; id: string; tag: string; lines: number } // id `t<tag>`
  | { kind: 'person'; id: string; entry: GlossaryOut } // id `e<entry id>`: a person row no character owns
  | { kind: 'personProposal'; id: string; proposal: GlossaryProposal } // id `g<proposal id>`
  | { kind: 'familyName'; id: string; proposal: FamilyNameProposal } // id `n<proposal id>`
  | { kind: 'identity'; id: string; proposal: IdentityProposal } // id `i<proposal id>`
export interface CharacterSources {
  characters: CharacterOut[]
  proposals: CharacterProposal[]
  speakers: SpeakerOut[]
  entries: GlossaryOut[]
  glossaryProposals: GlossaryProposal[]
  familyProposals?: FamilyNameProposal[]
  identityProposals?: IdentityProposal[]
}
export interface CharacterRows { waiting: CharacterRow[]; game: CharacterRow[]; noLines: CharacterRow[]; people: CharacterRow[]; rejected: CharacterRow[] }
export type CharacterFilter = 'all' | 'waiting' | 'unnamed' | 'no-lines' | 'rejected'

const MIN_BAR_PERCENT = 3

export const tagsOf = (c: CharacterOut): string[] => [c.name_jp, ...c.aliases]
/** A speaker tag as the server compares it: ASCII space, tab and U+3000 trimmed from both ends (`TAG_TRIM`). */
export const trimTag = (tag: string): string => tag.replace(/^[ \t\u3000]+|[ \t\u3000]+$/g, '')
export const holdsTag = (c: CharacterOut, tag: string): boolean => tagsOf(c).some((t) => trimTag(t) === trimTag(tag))
export const nameBoxOf = (c: CharacterOut): string => c.speaker_en || c.given_en || c.name_en || ''
/** The editable fields of a character, for the form's `initial`. */
export const bodyOf = (c: CharacterOut): CharacterBody => ({
  name_jp: c.name_jp, family_en: c.family_en, given_en: c.given_en, speaker_en: c.speaker_en, aliases: [...c.aliases],
  gender: c.gender, notes: c.notes, personality_prompt: c.personality_prompt,
})
export const joinName = (family: string, given: string): string => [family.trim(), given.trim()].filter(Boolean).join(' ')

export function linesLabel(n: number): string {
  return `${n.toLocaleString('en-US')} ${n === 1 ? 'line' : 'lines'}`
}

export function barWidth(lines: number, most: number): string {
  if (lines <= 0 || most <= 0) return '0%'
  const percent = Math.max(MIN_BAR_PERCENT, (lines / most) * 100)
  return `${Number(percent.toFixed(1))}%`
}

const isOpen = (p: { status: string }) => p.status === 'pending' || p.status === 'flagged'

export const allCharacterRows = (rows: CharacterRows): CharacterRow[] => [...rows.waiting, ...rows.game, ...rows.noLines, ...rows.people, ...rows.rejected]

export function buildCharacterRows({ characters, proposals, speakers, entries, glossaryProposals, familyProposals = [], identityProposals = [] }: CharacterSources): CharacterRows {
  const holder = (tag: string) => characters.find((c) => holdsTag(c, tag)) ?? null
  const proposalRow = (proposal: CharacterProposal): CharacterRow =>
    ({ kind: 'proposal', id: `p${proposal.id}`, proposal, character: proposal.payload.is_new ? null : holder(proposal.key) })
  const open = proposals.filter(isOpen)
  const openKeys = new Set(open.map((p) => trimTag(p.key)))
  const tags = speakers
    .filter((s) => !openKeys.has(trimTag(s.speaker)))
    .map((s): CharacterRow => ({ kind: 'tag', id: `t${s.speaker}`, tag: s.speaker, lines: s.lines }))
  const row = (character: CharacterOut): CharacterRow => ({ kind: 'character', id: `c${character.id}`, character })
  const byId = [...characters].sort((a, b) => a.id - b.id)
  const people = glossaryProposals.filter(isPersonProposal)
  const personProposalRow = (proposal: GlossaryProposal): CharacterRow => ({ kind: 'personProposal', id: `g${proposal.id}`, proposal })
  const familyRow = (proposal: FamilyNameProposal): CharacterRow => ({ kind: 'familyName', id: `n${proposal.id}`, proposal })
  const identityRow = (proposal: IdentityProposal): CharacterRow => ({ kind: 'identity', id: `i${proposal.id}`, proposal })
  return {
    waiting: [...open.map(proposalRow), ...familyProposals.filter(isOpen).map(familyRow), ...identityProposals.filter(isOpen).map(identityRow), ...people.filter(isOpen).map(personProposalRow), ...tags],
    game: byId.filter((c) => c.lines > 0).sort((a, b) => b.lines - a.lines).map(row),
    noLines: byId.filter((c) => c.lines === 0).map(row),
    people: unownedPeople(entries).map((entry): CharacterRow => ({ kind: 'person', id: `e${entry.id}`, entry })),
    rejected: [...proposals.filter((p) => p.status === 'rejected').map(proposalRow), ...familyProposals.filter((p) => p.status === 'rejected').map(familyRow), ...identityProposals.filter((p) => p.status === 'rejected').map(identityRow), ...people.filter((p) => p.status === 'rejected').map(personProposalRow)],
  }
}

function namesOf(c: CharacterOut): string[] {
  return [c.name_jp, c.name_en, c.family_en, c.given_en, c.speaker_en, ...c.aliases]
}

function searchTexts(row: CharacterRow): string[] {
  switch (row.kind) {
    case 'character': return namesOf(row.character)
    case 'proposal': return [row.proposal.key, row.proposal.payload.name, ...(row.character ? namesOf(row.character) : [])]
    case 'tag': return [row.tag]
    case 'person': return [row.entry.source_term, row.entry.target_term]
    case 'personProposal': return [row.proposal.key, row.proposal.payload.english]
    case 'familyName': return [row.proposal.key, row.proposal.payload.family_en]
    case 'identity': return [...row.proposal.payload.names]
  }
}

export function filterCharacterRows(rows: CharacterRows, filter: CharacterFilter, query: string): CharacterRows {
  const needle = fold(query.trim())
  const search = (list: CharacterRow[]) =>
    needle ? list.filter((r) => searchTexts(r).some((t) => fold(t).includes(needle))) : list
  const waiting = filter === 'unnamed' ? rows.waiting.filter((r) => r.kind === 'tag') : rows.waiting
  return {
    waiting: filter === 'all' || filter === 'waiting' || filter === 'unnamed' ? search(waiting) : [],
    game: filter === 'all' ? search(rows.game) : [],
    noLines: filter === 'all' || filter === 'no-lines' ? search(rows.noLines) : [],
    people: filter === 'all' ? search(rows.people) : [],
    rejected: filter === 'rejected' ? search(rows.rejected) : [],
  }
}

/**
 * `t<tag>` resolves to the tag row, then the open proposal keyed by it, then the character holding it, then a rejected
 * proposal. `e<entry>` of a person row a character owns resolves to that character (its first owner).
 */
export function findCharacterRow(rows: CharacterRows, id: string | null, entries: GlossaryOut[] = []): CharacterRow | null {
  if (!id) return null
  const all = allCharacterRows(rows)
  const exact = all.find((r) => r.id === id)
  if (!exact && id.startsWith('e')) {
    const owner = entries.find((e) => `e${e.id}` === id)?.owner_ids[0]
    return owner === undefined ? null : (all.find((r) => r.id === `c${owner}`) ?? null)
  }
  if (exact || !id.startsWith('t')) return exact ?? null
  const tag = trimTag(id.slice(1))
  const keyed = (list: CharacterRow[]) => list.find((r) => r.kind === 'proposal' && trimTag(r.proposal.key) === tag)
  const holder = [...rows.game, ...rows.noLines].find((r) => r.kind === 'character' && holdsTag(r.character, tag))
  return keyed(rows.waiting) ?? holder ?? keyed(rows.rejected) ?? null
}

export function characterPill(row: CharacterRow): { label: string; tone: 'ochre' | 'crimson' | 'neutral' } | null {
  switch (row.kind) {
    case 'character': return null
    case 'tag': return { label: 'Unnamed', tone: 'crimson' }
    case 'proposal':
      if (row.proposal.status === 'rejected') return { label: 'Rejected', tone: 'neutral' }
      if (row.proposal.status === 'flagged') return { label: 'Flagged', tone: 'crimson' }
      return { label: row.proposal.payload.is_new ? 'New character' : 'Style proposed', tone: 'ochre' }
    case 'person': return null
    case 'personProposal':
      if (row.proposal.status === 'rejected') return { label: 'Rejected', tone: 'neutral' }
      if (row.proposal.status === 'flagged') return { label: 'Flagged', tone: 'crimson' }
      return { label: 'Proposed', tone: 'ochre' }
    case 'familyName':
      if (row.proposal.status === 'rejected') return { label: 'Rejected', tone: 'neutral' }
      if (row.proposal.status === 'flagged') return { label: 'Flagged', tone: 'crimson' }
      return { label: 'Family name', tone: 'ochre' }
    case 'identity':
      if (row.proposal.status === 'rejected') return { label: 'Rejected', tone: 'neutral' }
      if (row.proposal.status === 'flagged') return { label: 'Flagged', tone: 'crimson' }
      return { label: 'Same person', tone: 'ochre' }
  }
}

export const titleOf = (row: CharacterRow): string => {
  switch (row.kind) {
    case 'character': return row.character.name_jp
    case 'proposal': return row.proposal.key
    case 'tag': return row.tag
    case 'person': return row.entry.source_term
    case 'personProposal': return row.proposal.key
    case 'familyName': return row.proposal.key
    case 'identity': return row.proposal.payload.names.join(' = ')
  }
}

/** The English name a proposal shows: the proposed one, or for a style the one the character has today. */
export const proposedName = ({ proposal: { payload }, character }: Extract<CharacterRow, { kind: 'proposal' }>): string =>
  payload.is_new ? payload.name : character?.name_en || payload.held.name_en

export function characterSubline(row: CharacterRow, hasCharacters: boolean): string {
  switch (row.kind) {
    case 'character': return row.character.name_en
    case 'tag': return hasCharacters ? `No character holds this tag · ${linesLabel(row.lines)}` : linesLabel(row.lines)
    case 'proposal': return [proposedName(row), linesLabel(row.proposal.payload.line_count)].filter(Boolean).join(' · ')
    case 'person': return row.entry.target_term
    case 'personProposal': return `${row.proposal.payload.english} · Reference`
    case 'familyName': return `${row.proposal.payload.family_en} · ${linesLabel(row.proposal.payload.line_count)}`
    case 'identity': return linesLabel(row.proposal.payload.sample_line_ids.length)
  }
}
