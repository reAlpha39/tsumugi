import type { JSX } from 'react'
import { Fact, FactsStrip, Pair } from './CharacterFacts'
import { linesLabel } from './characterRows'
import { JaName } from './JaName'
import { SampleLines } from './SampleLines'
import { secondaryButton } from '../common/buttons'

export interface SpeakerTagViewProps {
  slug: string
  tag: string
  lines: number
  error: string | null
  busy?: boolean // a write is being re-read: Edit waits
  onEdit: () => void
}

/** An unnamed speaker tag: the tag, its line count and its lines. Edit opens the new-character form. */
export function SpeakerTagView({ slug, tag, lines, error, busy = false, onEdit }: SpeakerTagViewProps): JSX.Element {
  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <dl className="min-w-0">
          <Pair label="Speaker tag"><JaName text={tag} /></Pair>
        </dl>
        <button type="button" disabled={busy} onClick={onEdit} className={`${secondaryButton} shrink-0`}>Edit</button>
      </div>
      {error && <p role="alert" className="mt-3 text-body text-crimson">{error}</p>}
      <FactsStrip>
        <Fact label="Lines">{linesLabel(lines)}</Fact>
      </FactsStrip>
      <SampleLines key={tag} slug={slug} params={{ speaker: tag }} />
    </div>
  )
}
