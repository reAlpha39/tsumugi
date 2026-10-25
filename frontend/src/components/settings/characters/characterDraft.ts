import type { CharacterBody, CharacterOut } from '../../../types'

export interface Draft {
  name_jp: string
  family_en: string
  given_en: string
  speaker_en: string
  aliases: string[]
  aliasInput: string
  gender: string
  notes: string
  personality_prompt: string
}

export const GENDERS: readonly string[] = ['male', 'female', 'non-binary', 'ambiguous', 'both', 'none']

export function draftOf(character: CharacterOut | null): Draft {
  if (!character) {
    return {
      name_jp: '',
      family_en: '',
      given_en: '',
      speaker_en: '',
      aliases: [],
      aliasInput: '',
      gender: '',
      notes: '',
      personality_prompt: '',
    }
  }
  return {
    name_jp: character.name_jp,
    family_en: character.family_en,
    given_en: character.given_en,
    speaker_en: character.speaker_en,
    aliases: [...character.aliases],
    aliasInput: '',
    gender: character.gender,
    notes: character.notes,
    personality_prompt: character.personality_prompt,
  }
}

export function mergeDraft(base: Draft, edits: Partial<Draft>): Draft {
  return { ...base, ...edits }
}

export function isDirty(base: Draft, edits: Partial<Draft>): boolean {
  if (edits.name_jp !== undefined && edits.name_jp !== base.name_jp) return true
  if (edits.family_en !== undefined && edits.family_en !== base.family_en) return true
  if (edits.given_en !== undefined && edits.given_en !== base.given_en) return true
  if (edits.speaker_en !== undefined && edits.speaker_en !== base.speaker_en) return true
  if (edits.gender !== undefined && edits.gender !== base.gender) return true
  if (edits.notes !== undefined && edits.notes !== base.notes) return true
  if (edits.personality_prompt !== undefined && edits.personality_prompt !== base.personality_prompt) return true
  if (edits.aliasInput !== undefined && edits.aliasInput.trim() !== '') return true
  if (edits.aliases !== undefined) {
    if (edits.aliases.length !== base.aliases.length) return true
    for (let i = 0; i < edits.aliases.length; i++) {
      if (edits.aliases[i] !== base.aliases[i]) return true
    }
  }
  return false
}

export function addAlias(aliases: string[], text: string): string[] {
  const trimmed = text.trim()
  if (!trimmed) return aliases
  const lower = trimmed.toLowerCase()
  if (aliases.some((a) => a.toLowerCase() === lower)) return aliases
  return [...aliases, trimmed]
}

export function toBody(draft: Draft): CharacterBody {
  return {
    name_jp: draft.name_jp,
    family_en: draft.family_en,
    given_en: draft.given_en,
    speaker_en: draft.speaker_en,
    aliases: addAlias(draft.aliases, draft.aliasInput),
    gender: draft.gender,
    notes: draft.notes,
    personality_prompt: draft.personality_prompt,
  }
}

export function groupCharacters(
  characters: CharacterOut[],
  query: string,
): { inGame: CharacterOut[]; noLines: CharacterOut[] } {
  const q = query.trim().toLowerCase()
  const matches = characters.filter((c) => {
    if (!q) return true
    return (
      c.name_jp.toLowerCase().includes(q) ||
      c.name_en.toLowerCase().includes(q) ||
      c.family_en.toLowerCase().includes(q) ||
      c.given_en.toLowerCase().includes(q) ||
      c.speaker_en.toLowerCase().includes(q) ||
      c.aliases.some((a) => a.toLowerCase().includes(q))
    )
  })

  const sortFn = (a: CharacterOut, b: CharacterOut) => {
    if (b.lines !== a.lines) return b.lines - a.lines
    return a.id - b.id
  }

  const inGame = matches.filter((c) => c.lines > 0).sort(sortFn)
  const noLines = matches.filter((c) => c.lines <= 0).sort(sortFn)

  return { inGame, noLines }
}

export function lineCount(n: number): string {
  if (n === 0) return '0'
  if (n === 1) return '1 line'
  return `${n} lines`
}
