import type { CharacterOut, GlossaryOut } from '../../types'

const NAME_PART_SPLIT = /[・･ 　]+/ // backend `characters.NAME_PART_SPLIT`
const GROUP_SPLIT = /[・･]/ // backend `person_names._GROUP_SPLIT`

const isPerson = (e: GlossaryOut) => e.category === 'person'
const byId = (list: GlossaryOut[]) => [...list].sort((a, b) => a.id - b.id)

/** A character's person rows by kind, in id order; a shared surname is listed under each of its holders. */
export function namesOf(characterId: number, entries: GlossaryOut[]): { names: GlossaryOut[]; address: GlossaryOut[]; nicknames: GlossaryOut[] } {
  const mine = byId(entries.filter((e) => isPerson(e) && e.owner_ids.includes(characterId)))
  return {
    names: mine.filter((e) => e.name_kind === 'name'),
    address: mine.filter((e) => e.name_kind === 'address'),
    nicknames: mine.filter((e) => e.name_kind !== 'name' && e.name_kind !== 'address'),
  }
}

/** Person rows no character owns, in id order. */
export const unownedPeople = (entries: GlossaryOut[]): GlossaryOut[] => byId(entries.filter((e) => isPerson(e) && e.owner_ids.length === 0))

function nameKeys(c: CharacterOut): string[] {
  const parts = c.name_jp.split(NAME_PART_SPLIT).filter(Boolean)
  return [...parts, parts.join(''), c.name_jp, ...c.aliases]
}

/**
 * A group speaker such as `一登・二乃・愛乃亜`: its name splits on the middle dot into two or more parts, each a key or
 * name part of another character. `ニコラ・ケフェウス` alone is one person. Same rule as backend `person_names.is_group`.
 */
export function isGroup(c: CharacterOut, characters: CharacterOut[]): boolean {
  const parts = c.name_jp.split(GROUP_SPLIT).filter(Boolean)
  if (parts.length < 2) return false
  const known = new Set(characters.filter((o) => o.name_jp !== c.name_jp).flatMap(nameKeys))
  return parts.every((p) => known.has(p))
}
