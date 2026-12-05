import type { CharacterBody, CharacterProposal } from '../../types'
import { trimTag } from './characterRows'

/** The form open on a proposed new character (Edit, then accept) or an unnamed tag (a new character from it). `item` is the ?item= it opened on. */
export type Compose =
  | { mode: 'accept'; item: string | null; proposal: CharacterProposal; sent: boolean; accepted: number | null } // sent: the accept went through; accepted: the character it made, once found
  | { mode: 'new'; item: string | null; tag: string; rowId: string } // rowId: the tag row's own id, which `leave` needs
  | { mode: 'blank'; item: string | null } // Add character: a new character by hand, no tag

export const acceptForm = (p: CharacterProposal): CharacterBody => ({
  name_jp: trimTag(p.key), family_en: '', given_en: p.payload.name, speaker_en: '', aliases: [trimTag(p.key)], gender: '', notes: '', personality_prompt: p.payload.style,
})
export const tagForm = (tag: string): CharacterBody => ({
  name_jp: tag, family_en: '', given_en: '', speaker_en: '', aliases: [tag], gender: '', notes: '', personality_prompt: '',
})

export const blankForm: CharacterBody = {
  name_jp: '', family_en: '', given_en: '', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '',
}
