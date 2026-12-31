import { useState, type JSX } from 'react'
import { Link } from 'react-router'
import type { CharacterOut, IdentityProposal, ProposalEdit } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { LineLink } from '../common/LineLink'
import { fieldLabel, textarea } from '../settings/fieldStyles'
import { useReportDirty } from '../settings/useDirty'
import { Fact, FactsStrip } from './CharacterFacts'
import { JaName } from './JaName'

export interface IdentityDetailProps {
  slug: string
  proposal: IdentityProposal
  /** The two characters, in the proposal's order; null where one is gone. */
  characters: [CharacterOut | null, CharacterOut | null]
  busy: boolean
  onAccept: (edit: ProposalEdit) => void
  onReject: () => void
  onRestore: () => void
  onDirtyChange: (dirty: boolean) => void
}

const WRAP = '[overflow-wrap:anywhere]'

/** Two characters the script says are one person: Accept appends each note to its character. The parent keys it by the proposal. */
export function IdentityDetail({ slug, proposal, characters, busy, onAccept, onReject, onRestore, onDirtyChange }: IdentityDetailProps): JSX.Element {
  const { payload } = proposal
  const [notes, setNotes] = useState<[string, string]>([payload.note_a, payload.note_b])
  const rejected = proposal.status === 'rejected'
  useReportDirty(!rejected && (notes[0] !== payload.note_a || notes[1] !== payload.note_b), onDirtyChange)
  const ready = notes.every((n) => n.trim())
  const setNote = (i: 0 | 1, text: string) => setNotes((old) => (i === 0 ? [text, old[1]] : [old[0], text]))
  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <h2 className={`min-w-0 text-[20px] font-semibold leading-[1.3] text-ink ${WRAP}`}>
          <JaName text={payload.names[0]} /> = <JaName text={payload.names[1]} />
        </h2>
        <div className="flex shrink-0 flex-wrap justify-end gap-2">
          {rejected ? (
            <button type="button" disabled={busy} onClick={onRestore} className={secondaryButton}>Restore</button>
          ) : (
            <>
              <button type="button" disabled={busy || !ready} onClick={() => onAccept({ note_a: notes[0].trim(), note_b: notes[1].trim() })} className={primaryButton}>Accept</button>
              <button type="button" disabled={busy} onClick={onReject} className={secondaryButton}>Reject</button>
            </>
          )}
        </div>
      </div>
      <FactsStrip>
        {payload.names.map((name, i) => {
          const character = characters[i]
          return (
            <Fact key={name} label={i === 0 ? 'First' : 'Second'}>
              {character ? (
                <Link to={`?tab=characters&item=c${character.id}`} className="text-indigo underline">
                  <JaName text={name} />{character.name_en ? ` (${character.name_en})` : ''}
                </Link>
              ) : <JaName text={name} />}
            </Fact>
          )
        })}
      </FactsStrip>
      {proposal.note && <p className={`mt-4 text-body text-muted ${WRAP}`}>{proposal.note}</p>}
      {([0, 1] as const).map((i) => (
        <label key={i} className={`mt-5 flex flex-col gap-1 ${fieldLabel}`}>
          <span>Note for <JaName text={payload.names[i]} /></span>
          {rejected ? (
            <p className={`text-body text-ink ${WRAP}`}>{notes[i]}</p>
          ) : (
            <textarea rows={2} disabled={busy} className={textarea} value={notes[i]} onChange={(e) => setNote(i, e.target.value)} />
          )}
        </label>
      ))}
      {proposal.samples.length > 0 && (
        <ul className="mt-5">
          {proposal.samples.map((sample) => (
            <li key={sample.line_id} className="flex items-start justify-between gap-3 border-t border-rule py-2 first:border-t-0">
              <div className={`min-w-0 ${WRAP}`}>
                <div lang="ja" className="text-muted">{sample.source}</div>
                {sample.translation && <div>{sample.translation}</div>}
              </div>
              <span className="shrink-0 text-meta"><LineLink slug={slug} id={sample.line_id} /></span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
