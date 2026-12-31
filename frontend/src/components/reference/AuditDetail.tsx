import { useId, useState, type JSX, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { AuditProposal, ProposalEdit } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { useReportDirty } from '../settings/useDirty'
import { acceptedBy, FORM_CAP, waitingReason } from './auditRows'
import { Fact, FactsStrip, Pair } from './CharacterFacts'
import { Renderings } from './Renderings'

export interface AuditDetailProps {
  slug: string
  item: AuditProposal
  busy: boolean
  onAccept: (edit: ProposalEdit) => void
  onReject: () => void
  onRollback: () => void
  onRestore: () => void
  onDirtyChange: (dirty: boolean) => void
}

/** The ticked spellings in group order: one is fixed, two to four make a flexible entry. */
function acceptEdit(ticked: string[]): ProposalEdit {
  const [english, ...rest] = ticked
  return rest.length === 0 ? { english, kind: 'fixed' } : { english, kind: 'flexible', forms: rest }
}

const BTN = 'rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'

function Band({ flagged, children }: { flagged: boolean; children: ReactNode }): JSX.Element {
  if (!flagged) return <>{children}</>
  return <div className="rounded-control border border-bad-line bg-bad-bg p-3">{children}</div>
}

export function AuditDetail({ slug, item, busy, onAccept, onReject, onRollback, onRestore, onDirtyChange }: AuditDetailProps): JSX.Element {
  const { payload, status } = item
  const [picked, setPicked] = useState<string[]>([])
  const noteId = useId()
  const isWaiting = status === 'pending' || status === 'flagged'
  const isAccepted = status === 'accepted'
  const edited = payload.live?.state === 'edited'
  const ticked = payload.groups.map((g) => g.spelling).filter((s) => picked.includes(s))
  useReportDirty(isWaiting && ticked.length > 0, onDirtyChange) // ticks are work too
  const tooMany = ticked.length > FORM_CAP
  const reason = status === 'flagged'
    ? payload.judged?.gate || payload.judged?.reason
    : isWaiting ? waitingReason(item) : status === 'declined' || status === 'rejected' ? item.note : null
  const entryId = payload.live?.entry?.id
  const toggle = (spelling: string) =>
    setPicked((prev) => (prev.includes(spelling) ? prev.filter((s) => s !== spelling) : [...prev, spelling]))

  return (
    <div>
      <Band flagged={status === 'flagged'}>
        {status === 'flagged' && <p className="mb-2 text-body font-semibold text-crimson">Flagged by the judge</p>}
        <div className="flex items-start justify-between gap-3">
          <dl className="flex min-w-0 flex-wrap gap-x-8 gap-y-2">
            <Pair label="Japanese"><span lang="ja">{item.key}</span></Pair>
            {isAccepted && <Pair label="English">{payload.english}</Pair>}
          </dl>
          {isAccepted && (
            <span className="flex shrink-0 items-center gap-2">
              {edited && <span id={noteId} className="text-meta text-muted">Edited since accepted</span>}
              <button type="button" disabled={busy || edited} aria-describedby={edited ? noteId : undefined} onClick={onRollback} className={BTN}>Roll back</button>
            </span>
          )}
          {status === 'rejected' && <button type="button" disabled={busy} onClick={onRestore} className={BTN}>Restore</button>}
        </div>
        <FactsStrip>
          {isAccepted ? (
            <>
              <Fact label="Kind">{payload.kind === 'flexible' ? 'Flexible' : 'Fixed'}</Fact>
              <Fact label="Accepted">{acceptedBy(item)}</Fact>
              <Fact label="Lines">{payload.term_lines}</Fact>
            </>
          ) : (
            <>
              <Fact label="Lines">{payload.term_lines}</Fact>
              <Fact label="Renderings">{payload.groups.length}</Fact>
              {payload.not_found.length > 0 && <Fact label="Not found">{payload.not_found.length} lines</Fact>}
            </>
          )}
        </FactsStrip>
        {reason && <p className="mt-2 text-body text-muted [overflow-wrap:anywhere]">{reason}</p>}
      </Band>
      <Renderings
        key={item.id}
        slug={slug}
        item={item}
        picked={isWaiting ? picked : undefined}
        onPick={toggle}
        disabled={busy}
      />
      {isWaiting && (
        <div className="mt-4 flex items-center gap-2">
          <button
            type="button"
            disabled={busy || ticked.length === 0 || tooMany}
            onClick={() => onAccept(acceptEdit(ticked))}
            className={primaryButton}
          >
            {ticked.length >= 2 ? 'Keep as flexible' : 'Use as fixed'}
          </button>
          {tooMany && <span className="text-meta text-muted">At most 4.</span>}
          <button type="button" disabled={busy} onClick={onReject} className={secondaryButton}>Not a term</button>
        </div>
      )}
      {isAccepted && entryId !== undefined && (
        <Link to={`?tab=glossary&item=e${entryId}`} className="mt-4 inline-block text-body text-indigo hover:underline">Open in Glossary</Link>
      )}
    </div>
  )
}
