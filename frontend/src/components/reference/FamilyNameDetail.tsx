import { useState, type JSX } from 'react'
import { Link } from 'react-router'
import type { CharacterOut, FamilyNameProposal, ProposalEdit } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { fieldLabel, input } from '../settings/fieldStyles'
import { useReportDirty } from '../settings/useDirty'
import { Fact, FactsStrip } from './CharacterFacts'
import { linesLabel } from './characterRows'
import { JaName } from './JaName'
import { SampleLines } from './SampleLines'

export interface FamilyNameDetailProps {
  slug: string
  proposal: FamilyNameProposal
  /** The character the family name goes to; null when it is gone. */
  character: CharacterOut | null
  busy: boolean
  onAccept: (edit: ProposalEdit) => void
  onReject: () => void
  onRestore: () => void
  onDirtyChange: (dirty: boolean) => void
}

/** A family name found in a full name: the one field is the English family name Accept sets. The parent keys it by the proposal. */
export function FamilyNameDetail({ slug, proposal, character, busy, onAccept, onReject, onRestore, onDirtyChange }: FamilyNameDetailProps): JSX.Element {
  const { payload } = proposal
  const [familyEn, setFamilyEn] = useState(payload.family_en)
  const rejected = proposal.status === 'rejected'
  useReportDirty(!rejected && familyEn !== payload.family_en, onDirtyChange)
  const english = character?.given_en || character?.name_en
  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <h2 className="min-w-0 text-[20px] font-semibold leading-[1.3] text-ink [overflow-wrap:anywhere]"><JaName text={proposal.key} /></h2>
        <div className="flex shrink-0 flex-wrap justify-end gap-2">
          {rejected ? (
            <button type="button" disabled={busy} onClick={onRestore} className={secondaryButton}>Restore</button>
          ) : (
            <>
              <button type="button" disabled={busy || !familyEn.trim()} onClick={() => onAccept({ family_en: familyEn.trim() })} className={primaryButton}>Accept</button>
              <button type="button" disabled={busy} onClick={onReject} className={secondaryButton}>Reject</button>
            </>
          )}
        </div>
      </div>
      <FactsStrip>
        <Fact label="Lines">{linesLabel(payload.line_count)}</Fact>
        <Fact label="Character">
          <Link to={`?tab=characters&item=c${payload.character_id}`} className="text-indigo underline">
            <JaName text={payload.name_jp} />{english ? ` (${english})` : ''}
          </Link>
        </Fact>
        <Fact label="Japanese name after"><JaName text={`${payload.family_jp} ${payload.name_jp}`} /></Fact>
      </FactsStrip>
      {!rejected && (
        <label className={`mt-5 flex max-w-sm flex-col gap-1 ${fieldLabel}`}>Family name
          <input disabled={busy} className={input} value={familyEn} onChange={(e) => setFamilyEn(e.target.value)} />
        </label>
      )}
      <SampleLines key={proposal.key} slug={slug} params={{ source: proposal.key }} />
    </div>
  )
}
