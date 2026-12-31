import { vi } from 'vitest'
import * as api from '../services/api'
import type { AuditProposal, CharacterOut, EntryFlag, PendingForm, Proposal, SpeakerOut } from '../types'
import { proposalsOut } from './factories'

interface Served {
  proposals?: Proposal[]
  forms?: PendingForm[]
  flags?: EntryFlag[]
  speakers?: SpeakerOut[]
  characters?: CharacterOut[]
  audit?: AuditProposal[]
}

/** Answers the reads of "Waiting for you" as the server would, and spies on the ones it must not make. */
export function serveWaiting({ proposals = [], forms = [], flags = [], speakers = [], characters = [], audit = [] }: Served = {}) {
  return {
    getProposals: vi.spyOn(api, 'getProposals').mockImplementation(async (_slug, kind = 'glossary') =>
      proposalsOut(proposals.filter((p) => p.kind === kind))),
    getPendingForms: vi.spyOn(api, 'getPendingForms').mockResolvedValue(forms),
    getEntryFlags: vi.spyOn(api, 'getEntryFlags').mockResolvedValue(flags),
    getSpeakers: vi.spyOn(api, 'getSpeakers').mockResolvedValue(speakers),
    getCharacters: vi.spyOn(api, 'getCharacters').mockResolvedValue(characters),
    getAudit: vi.spyOn(api, 'getAudit').mockImplementation(async (_slug, status) => ({
      job: null,
      counts: { waiting: 0, accepted: 0, declined: 0, rejected: 0 },
      items: audit.filter((a) => !status || a.status === status),
    })),
    getGlossary: vi.spyOn(api, 'getGlossary').mockResolvedValue([]),
    getStyleGuideHistory: vi.spyOn(api, 'getStyleGuideHistory').mockResolvedValue({ style_guide: '', cut: 0, items: [] }),
  }
}
