import type { JSX } from 'react'
import type { CharacterProposal } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Fact, FactsStrip, None, Pair, TagsFact } from './CharacterFacts'
import { linesLabel, trimTag } from './characterRows'
import { JaName } from './JaName'
import { SampleLines } from './SampleLines'
import { FlagLine } from './StyleChange'

export interface NewCharacterViewProps {
  slug: string
  proposal: CharacterProposal
  busy: boolean
  error: string | null
  onAccept: () => void
  onEditThenAccept: () => void
  onReject: () => void
  onRestore: () => void
}

/** A proposed new character: its key and proposed English, the facts the proposal holds, its style and the lines of its tag. */
export function NewCharacterView({ slug, proposal, busy, error, onAccept, onEditThenAccept, onReject, onRestore }: NewCharacterViewProps): JSX.Element {
  const { payload } = proposal
  const tag = trimTag(proposal.key)
  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <dl className="flex min-w-0 flex-wrap gap-x-10 gap-y-2">
          <Pair label="Japanese"><JaName text={proposal.key} /></Pair>
          <Pair label="English">{payload.name || <None />}</Pair>
        </dl>
        <div className="flex shrink-0 flex-wrap justify-end gap-2">
          {proposal.status === 'rejected' ? (
            <button type="button" disabled={busy} onClick={onRestore} className={secondaryButton}>Restore</button>
          ) : (
            <>
              <button type="button" disabled={busy} onClick={onAccept} className={primaryButton}>Accept</button>
              <button type="button" disabled={busy} onClick={onEditThenAccept} className={secondaryButton}>Edit, then accept</button>
              <button type="button" disabled={busy} onClick={onReject} className={secondaryButton}>Reject</button>
            </>
          )}
        </div>
      </div>
      {proposal.status === 'flagged' && <FlagLine payload={payload} className="mt-3" />}
      {error && <p role="alert" className="mt-3 text-body text-crimson">{error}</p>}
      <FactsStrip>
        <Fact label="Family name"><None /></Fact>
        <Fact label="Given name">{payload.name || <None />}</Fact>
        <Fact label="Name box">{payload.name || <None />}</Fact>
        <Fact label="Gender"><None /></Fact>
        <TagsFact tags={[tag]} />
        <Fact label="Lines">{linesLabel(payload.line_count)}</Fact>
      </FactsStrip>
      <section className="mt-7">
        <h3 className="mb-1.5 text-meta text-muted">Speaking style</h3>
        <p className="text-body [overflow-wrap:anywhere]">{payload.style || <None />}</p>
      </section>
      <SampleLines key={tag} slug={slug} params={{ speaker: tag }} />
    </div>
  )
}
