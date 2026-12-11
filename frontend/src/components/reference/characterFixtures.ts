import type { CharacterOut, CharacterProposal, FamilyNameProposal, IdentityProposal, SpeakerOut } from '../../types'

export function character(over: Partial<CharacterOut> & { id: number }): CharacterOut {
  return {
    name_jp: `名${over.id}`, name_en: '', family_en: '', given_en: '', speaker_en: '', aliases: [], gender: '', notes: '',
    personality_prompt: '', vndb_char_id: null, user_edited_fields: [], auto_named: false, lines: 0, ...over,
  }
}

export function characterProposal(
  over: Partial<CharacterProposal> & { id: number; key: string },
  payload: Partial<CharacterProposal['payload']> = {},
): CharacterProposal {
  return {
    kind: 'character', status: 'pending', note: null, samples: [], created_at: '2026-12-05', decided_at: null, ...over,
    payload: { name: '', is_new: false, style: '', held: { name_en: '', gender: '', notes: '' }, line_count: 0, sample_line_ids: [], ...payload },
  }
}

export function familyProposal(
  over: Partial<FamilyNameProposal> & { id: number },
  payload: Partial<FamilyNameProposal['payload']> = {},
): FamilyNameProposal {
  return {
    kind: 'family_name', key: '常坂一登', status: 'pending', note: null, samples: [], created_at: '2026-12-09', decided_at: null, ...over,
    payload: { character_id: 1, name_jp: '一登', family_jp: '常坂', family_en: 'Tokisaka', line_count: 22, sample_line_ids: [], ...payload },
  }
}

export function identityProposal(
  over: Partial<IdentityProposal> & { id: number },
  payload: Partial<IdentityProposal['payload']> = {},
): IdentityProposal {
  return {
    kind: 'identity', key: '1-2', status: 'pending', note: '#5 says so.', samples: [], created_at: '2026-12-11', decided_at: null, ...over,
    payload: { character_ids: [1, 2], names: ['桜来 瑞花', '由岐子'], note_a: 'Real name is 由岐子.', note_b: 'Same person as 瑞花.', sample_line_ids: [5, 6], ...payload },
  }
}

export const speakerTag = (speaker: string, lines: number): SpeakerOut => ({ speaker, lines })
