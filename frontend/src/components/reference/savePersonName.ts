import { createGlossaryEntry, updateGlossaryEntry } from '../../services/api'
import type { GlossaryBody } from '../../types'

/**
 * Save a name row and link it to the character if the server did not already match it to them.
 * Resolves to false when the row was saved but the link failed; rejects when the save was refused.
 */
export async function savePersonName(slug: string, characterId: number, entryId: number | null, body: GlossaryBody): Promise<boolean> {
  const saved = entryId === null ? await createGlossaryEntry(slug, body) : await updateGlossaryEntry(slug, entryId, body)
  if (saved.category !== 'person' || saved.owner_ids.includes(characterId)) return true
  try {
    await updateGlossaryEntry(slug, saved.id, { character_id: characterId })
    return true
  } catch {
    return false
  }
}
