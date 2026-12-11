import { describe, expect, it } from 'vitest'
import type { CharacterOut, CharacterProposal, GlossaryProposal, SpeakerOut } from '../../types'
import {
  barWidth, buildCharacterRows as build, characterPill, characterSubline, filterCharacterRows, findCharacterRow, linesLabel,
  nameBoxOf, type CharacterRow, type CharacterSources,
} from './characterRows'
import { familyProposal, identityProposal } from './characterFixtures'
import { accepted, entry } from './entryFixtures'

/** Most cases carry no glossary rows. */
const buildCharacterRows = (s: Omit<CharacterSources, 'entries' | 'glossaryProposals'> & Partial<CharacterSources>) =>
  build({ entries: [], glossaryProposals: [], ...s })

function character(over: Partial<CharacterOut> & { id: number }): CharacterOut {
  return {
    name_jp: `名${over.id}`, name_en: '', family_en: '', given_en: '', speaker_en: '', aliases: [], gender: '', notes: '',
    personality_prompt: '', vndb_char_id: null, user_edited_fields: [], auto_named: false, lines: 0, ...over,
  }
}

function proposal(over: Partial<CharacterProposal> & { id: number; key: string }, payload: Partial<CharacterProposal['payload']> = {}): CharacterProposal {
  return {
    kind: 'character', status: 'pending', note: null, samples: [], created_at: '2026-12-05', decided_at: null, ...over,
    payload: { name: '', is_new: false, style: '', held: { name_en: '', gender: '', notes: '' }, line_count: 0, sample_line_ids: [], ...payload },
  }
}

const ria = character({ id: 1, name_jp: '莉亜', name_en: 'Ria', family_en: '', given_en: 'Ria', aliases: ['りあ'], lines: 412 })
const ken = character({ id: 2, name_jp: '健', name_en: 'Ken', given_en: 'Ken', lines: 1020 })
const ghost = character({ id: 3, name_jp: '幽', name_en: 'Yuu', lines: 0 })
const tag = (speaker: string, lines: number): SpeakerOut => ({ speaker, lines })
const ids = (rows: CharacterRow[]) => rows.map((r) => r.id)

describe('buildCharacterRows', () => {
  it('a style proposal and its character give a waiting row and a game row', () => {
    const style = proposal({ id: 7, key: '莉亜' }, { line_count: 412 })
    const rows = buildCharacterRows({ characters: [ria], proposals: [style], speakers: [] })
    expect(ids(rows.waiting)).toEqual(['p7'])
    expect(ids(rows.game)).toEqual(['c1'])
    expect(rows.waiting[0]).toMatchObject({ kind: 'proposal', character: ria })
  })

  it('a tag with an open new-character proposal is not an unnamed row; with only a rejected one it is', () => {
    const open = proposal({ id: 1, key: '店長' }, { is_new: true })
    const rejected = proposal({ id: 2, key: '客', status: 'rejected' }, { is_new: true })
    const rows = buildCharacterRows({ characters: [], proposals: [open, rejected], speakers: [tag('店長', 5), tag('客', 3)] })
    expect(ids(rows.waiting)).toEqual(['p1', 't客'])
    expect(ids(rows.rejected)).toEqual(['p2'])
  })

  it('a style proposal whose key no character holds keeps its row, with character null', () => {
    const rows = buildCharacterRows({ characters: [ken], proposals: [proposal({ id: 4, key: '誰か' })], speakers: [] })
    expect(rows.waiting[0]).toMatchObject({ kind: 'proposal', character: null })
  })

  it('accepted proposals make no row; flagged ones wait', () => {
    const rows = buildCharacterRows({
      characters: [],
      proposals: [proposal({ id: 1, key: 'a', status: 'accepted' }), proposal({ id: 2, key: 'b', status: 'flagged' })],
      speakers: [],
    })
    expect(ids(rows.waiting)).toEqual(['p2'])
    expect(rows.rejected).toEqual([])
  })

  it('game rows sort by lines, most first; no-lines rows by id', () => {
    const rows = buildCharacterRows({ characters: [ghost, ria, character({ id: 0, lines: 0 }), ken], proposals: [], speakers: [] })
    expect(ids(rows.game)).toEqual(['c2', 'c1'])
    expect(ids(rows.noLines)).toEqual(['c0', 'c3'])
  })
})

describe('findCharacterRow', () => {
  const style = proposal({ id: 7, key: '莉亜' })
  const open = proposal({ id: 8, key: '店長' }, { is_new: true })
  const rejected = proposal({ id: 9, key: '客', status: 'rejected' }, { is_new: true })
  const rows = buildCharacterRows({ characters: [ria], proposals: [style, open, rejected], speakers: [tag('店員', 2), tag('客', 1)] })

  it('resolves t<tag> to the tag, then the open proposal, then the holding character, then the rejected proposal', () => {
    expect(findCharacterRow(rows, 't店員')).toMatchObject({ kind: 'tag', tag: '店員' })
    expect(findCharacterRow(rows, 't店長')).toMatchObject({ kind: 'proposal', id: 'p8' })
    expect(findCharacterRow(rows, 'tりあ')).toMatchObject({ kind: 'character', id: 'c1' })
    expect(findCharacterRow(rows, 't客')).toMatchObject({ kind: 'tag' }) // the tag row still wins over the rejected proposal
  })

  it('finds a rejected proposal by its id, and null for nothing', () => {
    expect(findCharacterRow(rows, 'p9')).toMatchObject({ kind: 'proposal' })
    expect(findCharacterRow(rows, 'c99')).toBeNull()
    expect(findCharacterRow(rows, null)).toBeNull()
  })

  it('t<tag> falls back to a rejected proposal when no tag row exists', () => {
    const only = buildCharacterRows({ characters: [], proposals: [rejected], speakers: [] })
    expect(findCharacterRow(only, 't客')).toMatchObject({ kind: 'proposal', id: 'p9' })
  })
})

describe('filterCharacterRows', () => {
  const rows = buildCharacterRows({
    characters: [ria, ken, ghost],
    proposals: [proposal({ id: 7, key: '莉亜' }), proposal({ id: 9, key: '客', status: 'rejected' }, { is_new: true })],
    speakers: [tag('店員', 2)],
  })

  it('search folds fullwidth and case: "ＲＩＡ" finds Ria; "りあ" finds a character with that alias', () => {
    expect(ids(filterCharacterRows(rows, 'all', 'ＲＩＡ').game)).toEqual(['c1'])
    expect(ids(filterCharacterRows(rows, 'all', 'りあ').game)).toEqual(['c1'])
    expect(ids(filterCharacterRows(rows, 'all', '店').waiting)).toEqual(['t店員'])
    expect(ids(filterCharacterRows(rows, 'all', '莉亜').waiting)).toEqual(['p7'])
  })

  it('each filter keeps only its groups', () => {
    const f = (name: Parameters<typeof filterCharacterRows>[1]) => {
      const out = filterCharacterRows(rows, name, '')
      return [ids(out.waiting), ids(out.game), ids(out.noLines), ids(out.rejected)]
    }
    expect(f('all')).toEqual([['p7', 't店員'], ['c2', 'c1'], ['c3'], []])
    expect(f('waiting')).toEqual([['p7', 't店員'], [], [], []])
    expect(f('unnamed')).toEqual([['t店員'], [], [], []])
    expect(f('no-lines')).toEqual([[], [], ['c3'], []])
    expect(f('rejected')).toEqual([[], [], [], ['p9']])
  })
})

describe('labels', () => {
  const style = buildCharacterRows({ characters: [ria], proposals: [proposal({ id: 7, key: '莉亜' }, { line_count: 412 })], speakers: [tag('店員', 214)] })

  it('sublines', () => {
    expect(characterSubline(style.waiting[0], true)).toBe('Ria · 412 lines')
    expect(characterSubline(style.waiting[1], true)).toBe('No character holds this tag · 214 lines')
    expect(characterSubline(style.waiting[1], false)).toBe('214 lines')
    expect(characterSubline(style.game[0], true)).toBe('Ria')
    expect(linesLabel(1)).toBe('1 line')
    expect(linesLabel(1020)).toBe('1,020 lines')
    expect(linesLabel(0)).toBe('0 lines')
  })

  it('a new-character proposal reads its own name', () => {
    const rows = buildCharacterRows({ characters: [], proposals: [proposal({ id: 1, key: '店長' }, { is_new: true, name: 'Manager', line_count: 5 })], speakers: [] })
    expect(characterSubline(rows.waiting[0], false)).toBe('Manager · 5 lines')
  })

  it('pills', () => {
    const more = buildCharacterRows({
      characters: [],
      proposals: [
        proposal({ id: 1, key: 'a' }), proposal({ id: 2, key: 'b' }, { is_new: true }),
        proposal({ id: 3, key: 'c', status: 'flagged' }), proposal({ id: 4, key: 'd', status: 'rejected' }),
      ],
      speakers: [tag('e', 1)],
    })
    const pill = (r: CharacterRow) => characterPill(r)
    expect(pill(more.waiting[0])).toEqual({ label: 'Style proposed', tone: 'ochre' })
    expect(pill(more.waiting[1])).toEqual({ label: 'New character', tone: 'ochre' })
    expect(pill(more.waiting[2])).toEqual({ label: 'Flagged', tone: 'crimson' })
    expect(pill(more.waiting[3])).toEqual({ label: 'Unnamed', tone: 'crimson' })
    expect(pill(more.rejected[0])).toEqual({ label: 'Rejected', tone: 'neutral' })
    expect(pill({ kind: 'character', id: 'c1', character: ria })).toBeNull()
  })

  it('barWidth', () => {
    expect(barWidth(0, 1020)).toBe('0%')
    expect(barWidth(12, 1020)).toBe('3%')
    expect(barWidth(356, 1020)).toBe('34.9%')
    expect(barWidth(1020, 1020)).toBe('100%')
  })

  it('nameBoxOf falls back to the given name, then English', () => {
    expect(nameBoxOf(character({ id: 1, speaker_en: 'Ri', given_en: 'Ria', name_en: 'Ria K' }))).toBe('Ri')
    expect(nameBoxOf(character({ id: 1, given_en: 'Ria', name_en: 'Ria K' }))).toBe('Ria')
    expect(nameBoxOf(character({ id: 1, name_en: 'Ria K' }))).toBe('Ria K')
    expect(nameBoxOf(character({ id: 1 }))).toBe('')
  })
})

describe('speaker tags with surrounding whitespace', () => {
  const holder = character({ id: 9, name_jp: '店長', aliases: ['客　'] }) // U+3000 after the alias
  it('a tag row finds the character holding the tag with trailing space', () => {
    const rows = buildCharacterRows({ characters: [holder], proposals: [], speakers: [] })
    expect(findCharacterRow(rows, 't客')).toMatchObject({ kind: 'character', id: 'c9' })
    expect(findCharacterRow(rows, 't 客 ')).toMatchObject({ kind: 'character', id: 'c9' })
  })
  it('a style proposal keyed with the spaced tag finds its holder', () => {
    const p = proposal({ id: 3, key: ' 客' })
    const rows = buildCharacterRows({ characters: [holder], proposals: [p], speakers: [] })
    expect(rows.waiting[0]).toMatchObject({ kind: 'proposal', character: holder })
  })
  it('an open proposal keyed with the spaced tag hides the plain tag row', () => {
    const open = proposal({ id: 4, key: '客 ' }, { is_new: true })
    const rows = buildCharacterRows({ characters: [], proposals: [open], speakers: [tag('客', 2)] })
    expect(ids(rows.waiting)).toEqual(['p4'])
  })
})

describe('person names', () => {
  const personProposal = (id: number, status: GlossaryProposal['status'], category: 'person' | 'other' = 'person'): GlossaryProposal =>
    accepted({ id, key: `人${id}`, status, payload: { ...accepted().payload, english: `P${id}`, category } })
  const person = (id: number, owner_ids: number[]) =>
    entry({ id, source_term: `名前${id}`, target_term: `Name${id}`, category: 'person', owner_ids })

  it('person proposals wait on Characters and unowned people get their own group', () => {
    const rows = buildCharacterRows({
      characters: [ria],
      proposals: [proposal({ id: 7, key: '莉亜' })],
      speakers: [tag('客', 2)],
      entries: [person(12, []), person(11, [1]), person(10, []), entry({ id: 13 })],
      glossaryProposals: [personProposal(4, 'pending'), personProposal(5, 'flagged'), personProposal(6, 'accepted'), personProposal(8, 'rejected'), personProposal(9, 'pending', 'other')],
    })
    expect(ids(rows.waiting)).toEqual(['p7', 'g4', 'g5', 't客'])
    expect(ids(rows.people)).toEqual(['e10', 'e12'])
    expect(ids(rows.rejected)).toEqual(['g8'])
    expect(rows.people[0]).toMatchObject({ kind: 'person', entry: { id: 10 } })
    expect(characterPill(rows.waiting[1])).toEqual({ label: 'Proposed', tone: 'ochre' })
    expect(characterPill(rows.waiting[2])).toEqual({ label: 'Flagged', tone: 'crimson' })
    expect(characterPill(rows.rejected[0])).toEqual({ label: 'Rejected', tone: 'neutral' })
    expect(characterPill(rows.people[0])).toBeNull()
    expect(characterSubline(rows.waiting[1], true)).toBe('P4 · Reference')
    expect(characterSubline(rows.people[0], true)).toBe('Name10')
  })

  it('people show under All only, and search reads their Japanese and English', () => {
    const rows = buildCharacterRows({ characters: [], proposals: [], speakers: [], entries: [person(10, []), person(12, [])], glossaryProposals: [] })
    expect(ids(filterCharacterRows(rows, 'all', '').people)).toEqual(['e10', 'e12'])
    expect(ids(filterCharacterRows(rows, 'waiting', '').people)).toEqual([])
    expect(ids(filterCharacterRows(rows, 'no-lines', '').people)).toEqual([])
    expect(ids(filterCharacterRows(rows, 'all', 'name12').people)).toEqual(['e12'])
    expect(ids(filterCharacterRows(rows, 'all', '名前10').people)).toEqual(['e10'])
  })

  it('e<id> finds an unowned person row, else the character the row belongs to', () => {
    const entries = [person(10, []), person(11, [1])]
    const rows = buildCharacterRows({ characters: [ria], proposals: [], speakers: [], entries, glossaryProposals: [personProposal(4, 'pending')] })
    expect(findCharacterRow(rows, 'e10', entries)).toMatchObject({ kind: 'person' })
    expect(findCharacterRow(rows, 'e11', entries)).toMatchObject({ kind: 'character', id: 'c1' })
    expect(findCharacterRow(rows, 'e99', entries)).toBeNull()
    expect(findCharacterRow(rows, 'g4', entries)).toMatchObject({ kind: 'personProposal' })
  })
})

describe('family name proposals', () => {
  it('an open one waits as n<id>, a rejected one is Rejected, an accepted one is left out', () => {
    const rows = buildCharacterRows({
      characters: [ria], proposals: [], speakers: [],
      familyProposals: [familyProposal({ id: 7 }), familyProposal({ id: 8, status: 'flagged' }), familyProposal({ id: 9, status: 'rejected' }), familyProposal({ id: 10, status: 'accepted' })],
    })
    expect(ids(rows.waiting)).toEqual(['n7', 'n8'])
    expect(ids(rows.rejected)).toEqual(['n9'])
    expect(characterPill(rows.waiting[0])).toEqual({ label: 'Family name', tone: 'ochre' })
    expect(characterPill(rows.waiting[1])).toEqual({ label: 'Flagged', tone: 'crimson' })
    expect(characterPill(rows.rejected[0])).toEqual({ label: 'Rejected', tone: 'neutral' })
    expect(characterSubline(rows.waiting[0], true)).toBe('Tokisaka · 22 lines')
    expect(findCharacterRow(rows, 'n7')).toMatchObject({ kind: 'familyName', id: 'n7' })
  })

  it('search reads the key and the family name', () => {
    const rows = buildCharacterRows({ characters: [], proposals: [], speakers: [], familyProposals: [familyProposal({ id: 7 })] })
    expect(ids(filterCharacterRows(rows, 'all', '常坂一').waiting)).toEqual(['n7'])
    expect(ids(filterCharacterRows(rows, 'all', 'tokisaka').waiting)).toEqual(['n7'])
    expect(ids(filterCharacterRows(rows, 'all', 'nobody').waiting)).toEqual([])
  })
})

describe('identity proposals', () => {
  it('an open one waits as i<id> with its evidence count, a rejected one is Rejected, an accepted one is left out', () => {
    const rows = buildCharacterRows({
      characters: [ria], proposals: [], speakers: [],
      identityProposals: [identityProposal({ id: 3 }), identityProposal({ id: 4, status: 'rejected' }), identityProposal({ id: 5, status: 'accepted' })],
    })
    expect(ids(rows.waiting)).toEqual(['i3'])
    expect(ids(rows.rejected)).toEqual(['i4'])
    expect(characterPill(rows.waiting[0])).toEqual({ label: 'Same person', tone: 'ochre' })
    expect(characterSubline(rows.waiting[0], true)).toBe('2 lines')
    expect(ids(filterCharacterRows(rows, 'all', '由岐子').waiting)).toEqual(['i3'])
  })
})
