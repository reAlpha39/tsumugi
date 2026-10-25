import { describe, expect, test } from 'vitest'
import type { CharacterOut } from '../../../types'
import {
  addAlias,
  draftOf,
  GENDERS,
  groupCharacters,
  isDirty,
  lineCount,
  mergeDraft,
  toBody,
} from './characterDraft'

const suginami: CharacterOut = {
  id: 1,
  name_jp: '杉並',
  name_en: 'Sugi Nami',
  family_en: 'Sugi',
  given_en: 'Nami',
  speaker_en: 'Sugi',
  aliases: ['杉並くん'],
  gender: 'male',
  notes: 'Class clown',
  personality_prompt: 'Teasing',
  vndb_char_id: 'c1',
  user_edited_fields: [],
  auto_named: false,
  lines: 12,
}

const nemu: CharacterOut = {
  id: 2,
  name_jp: '朝倉ねむ',
  name_en: 'Asakura Nemu',
  family_en: 'Asakura',
  given_en: 'Nemu',
  speaker_en: 'Nemu',
  aliases: ['ねむ'],
  gender: 'female',
  notes: 'Adopted sister',
  personality_prompt: 'Gentle',
  vndb_char_id: 'c2',
  user_edited_fields: [],
  auto_named: false,
  lines: 404,
}

describe('characterDraft', () => {
  test('GENDERS contains exactly the six VNDB words', () => {
    expect(GENDERS).toEqual(['male', 'female', 'non-binary', 'ambiguous', 'both', 'none'])
  })

  test('draftOf(null) is all empty with empty aliases and aliasInput', () => {
    const draft = draftOf(null)
    expect(draft).toEqual({
      name_jp: '',
      family_en: '',
      given_en: '',
      speaker_en: '',
      aliases: [],
      aliasInput: '',
      gender: '',
      notes: '',
      personality_prompt: '',
    })
  })

  test('draftOf copies character fields and aliases stay an array without joining', () => {
    const draft = draftOf(suginami)
    expect(draft).toEqual({
      name_jp: '杉並',
      family_en: 'Sugi',
      given_en: 'Nami',
      speaker_en: 'Sugi',
      aliases: ['杉並くん'],
      aliasInput: '',
      gender: 'male',
      notes: 'Class clown',
      personality_prompt: 'Teasing',
    })
    expect(draft.aliases).not.toBe(suginami.aliases)
    expect(Array.isArray(draft.aliases)).toBe(true)
  })

  test('mergeDraft lets edits win over base', () => {
    const base = draftOf(suginami)
    const merged = mergeDraft(base, { given_en: 'Nami-kun', aliases: ['杉並', '杉並くん'] })
    expect(merged.given_en).toBe('Nami-kun')
    expect(merged.family_en).toBe('Sugi')
    expect(merged.aliases).toEqual(['杉並', '杉並くん'])
  })

  test('isDirty is false for empty edits, true for changed field, false when typed back', () => {
    const base = draftOf(suginami)
    expect(isDirty(base, {})).toBe(false)
    expect(isDirty(base, { given_en: 'Nami-kun' })).toBe(true)
    expect(isDirty(base, { given_en: 'Nami' })).toBe(false)
  })

  test('isDirty is true for non-empty aliasInput, false for blank spaces only', () => {
    const base = draftOf(suginami)
    expect(isDirty(base, { aliasInput: 'ねむ' })).toBe(true)
    expect(isDirty(base, { aliasInput: '   ' })).toBe(false)
    expect(isDirty(base, { aliasInput: '' })).toBe(false)
  })

  test('isDirty compares aliases by content', () => {
    const base = draftOf(suginami)
    expect(isDirty(base, { aliases: ['杉並くん'] })).toBe(false)
    expect(isDirty(base, { aliases: ['杉並くん', 'スギナミ'] })).toBe(true)
    expect(isDirty(base, { aliases: [] })).toBe(true)
  })

  test('addAlias trims, ignores empty/whitespace, and ignores case-insensitive duplicate', () => {
    expect(addAlias(['A'], '')).toEqual(['A'])
    expect(addAlias(['A'], '  ')).toEqual(['A'])
    expect(addAlias(['A'], ' b ')).toEqual(['A', 'b'])
    expect(addAlias(['A', 'b'], 'a')).toEqual(['A', 'b'])
    expect(addAlias(['A', 'b'], ' B ')).toEqual(['A', 'b'])
  })

  test('toBody has the eight keys and no aliasInput, adding pending aliasInput', () => {
    const draft = {
      ...draftOf(suginami),
      aliasInput: ' ねむ ',
    }
    const body = toBody(draft)
    expect(body).toEqual({
      name_jp: '杉並',
      family_en: 'Sugi',
      given_en: 'Nami',
      speaker_en: 'Sugi',
      aliases: ['杉並くん', 'ねむ'],
      gender: 'male',
      notes: 'Class clown',
      personality_prompt: 'Teasing',
    })
    expect((body as Record<string, unknown>).aliasInput).toBeUndefined()
    expect((body as Record<string, unknown>).name_en).toBeUndefined()
  })

  test('groupCharacters splits on lines > 0, sorts by lines descending then id, filters by all fields', () => {
    const c1 = { ...suginami, id: 1, lines: 12 }
    const c2 = { ...nemu, id: 2, lines: 404 }
    const c3 = { ...suginami, id: 3, name_jp: 'さくら', name_en: 'Sakura Yoshino', family_en: 'Yoshino', given_en: 'Sakura', speaker_en: 'Sakura', aliases: ['さくらちゃん'], lines: 12 }
    const c4 = { ...suginami, id: 4, name_jp: 'ことり', name_en: 'Kotori Shirakawa', family_en: 'Shirakawa', given_en: 'Kotori', speaker_en: 'Kotori', aliases: [], lines: 0 }
    const c5 = { ...suginami, id: 5, name_jp: '美春', name_en: 'Miharu Amakase', family_en: 'Amakase', given_en: 'Miharu', speaker_en: 'Miharu', aliases: ['ロボ'], lines: 0 }

    const all = [c1, c2, c3, c4, c5]

    // Empty query: groups split on lines > 0, inGame sorted by lines desc (404, then 12 with id tie-break 1, 3)
    const grouped = groupCharacters(all, '')
    expect(grouped.inGame.map((c) => c.id)).toEqual([2, 1, 3])
    expect(grouped.noLines.map((c) => c.id)).toEqual([4, 5])

    // Query by Japanese name
    expect(groupCharacters(all, 'ねむ').inGame.map((c) => c.id)).toEqual([2])
    // Query by English name
    expect(groupCharacters(all, 'shirakawa').noLines.map((c) => c.id)).toEqual([4])
    // Query by family name
    expect(groupCharacters(all, 'yoshino').inGame.map((c) => c.id)).toEqual([3])
    // Query by given name
    expect(groupCharacters(all, 'nami').inGame.map((c) => c.id)).toEqual([1])
    // Query by speaker name
    expect(groupCharacters(all, 'kotori').noLines.map((c) => c.id)).toEqual([4])
    // Query by alias
    expect(groupCharacters(all, 'ロボ').noLines.map((c) => c.id)).toEqual([5])

    // No match
    const noMatch = groupCharacters(all, 'nonexistent')
    expect(noMatch.inGame).toEqual([])
    expect(noMatch.noLines).toEqual([])
  })

  test('lineCount handles 0, 1, and many', () => {
    expect(lineCount(0)).toBe('0')
    expect(lineCount(1)).toBe('1 line')
    expect(lineCount(404)).toBe('404 lines')
  })
})
