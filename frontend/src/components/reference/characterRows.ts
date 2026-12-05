import type { CharacterBody, CharacterOut, CharacterProposal, SpeakerOut } from '../../types'
import { fold } from './fold'

export type CharacterRow =
  | { kind: 'character'; id: string; character: CharacterOut } // id `c<id>`
  | { kind: 'proposal'; id: string; proposal: CharacterProposal; character: CharacterOut | null } // id `p<id>`; character = the one holding a style proposal's key
  | { kind: 'tag'; id: string; tag: string; lines: number } // id `t<tag>`
export interface CharacterSources { characters: CharacterOut[]; proposals: CharacterProposal[]; speakers: SpeakerOut[] }
export interface CharacterRows { waiting: CharacterRow[]; game: CharacterRow[]; noLines: CharacterRow[]; rejected: CharacterRow[] }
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

const isOpen = (p: CharacterProposal) => p.status === 'pending' || p.status === 'flagged'

export function buildCharacterRows({ characters, proposals, speakers }: CharacterSources): CharacterRows {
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
  return {
    waiting: [...open.map(proposalRow), ...tags],
    game: byId.filter((c) => c.lines > 0).sort((a, b) => b.lines - a.lines).map(row),
    noLines: byId.filter((c) => c.lines === 0).map(row),
    rejected: proposals.filter((p) => p.status === 'rejected').map(proposalRow),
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
    rejected: filter === 'rejected' ? search(rows.rejected) : [],
  }
}

/** `t<tag>` resolves to the tag row, then the open proposal keyed by it, then the character holding it, then a rejected proposal. */
export function findCharacterRow(rows: CharacterRows, id: string | null): CharacterRow | null {
  if (!id) return null
  const all = [...rows.waiting, ...rows.game, ...rows.noLines, ...rows.rejected]
  const exact = all.find((r) => r.id === id)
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
  }
}

export function characterSubline(row: CharacterRow, hasCharacters: boolean): string {
  switch (row.kind) {
    case 'character': return row.character.name_en
    case 'tag': return hasCharacters ? `No character holds this tag · ${linesLabel(row.lines)}` : linesLabel(row.lines)
    case 'proposal': {
      const { payload } = row.proposal
      const english = payload.is_new ? payload.name : row.character?.name_en || payload.held.name_en
      return [english, linesLabel(payload.line_count)].filter(Boolean).join(' · ')
    }
  }
}
