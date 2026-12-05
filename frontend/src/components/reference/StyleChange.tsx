import { useState, type JSX } from 'react'
import type { CharacterProposal } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { LineLink } from '../common/LineLink'
import { textarea } from '../settings/fieldStyles'
import { useReportDirty } from '../settings/useDirty'
import { useFocusBox } from './useFocusBox'

export interface StyleChangeProps {
  slug: string // for the #line links
  proposal: CharacterProposal
  busy: boolean
  onAccept: (style?: string) => void
  onReject: () => void
  onRestore: () => void
  onDirtyChange: (dirty: boolean) => void
  focused: boolean
}

const WRAP = '[overflow-wrap:anywhere]'

/** "Flagged by the judge: <gate or reason>", or "by the name check" when that runner flagged it. */
function flagReason({ judged }: CharacterProposal['payload']): string {
  const who = judged?.runner === 'name check' ? 'the name check' : 'the judge'
  return `Flagged by ${who}: ${judged?.gate || judged?.reason || ''}`.trimEnd()
}

/** The crimson-outlined flag line. */
export function FlagLine({ payload, className = '' }: { payload: CharacterProposal['payload']; className?: string }): JSX.Element {
  return <p className={`rounded-control border border-bad-line px-2 py-1 text-crimson ${WRAP} ${className}`}>{flagReason(payload)}</p>
}

/** A waiting (or rejected) change to a character's speaking style, with its sample lines. The parent keys it by the proposal. */
export function StyleChange({ slug, proposal, busy, onAccept, onReject, onRestore, onDirtyChange, focused }: StyleChangeProps): JSX.Element {
  const ref = useFocusBox<HTMLDivElement>(focused)
  const [edit, setEdit] = useState<string | null>(null)
  const { style } = proposal.payload
  useReportDirty(edit !== null && edit !== style, onDirtyChange)
  const rejected = proposal.status === 'rejected'

  const buttons = rejected ? (
    <button type="button" disabled={busy} onClick={onRestore} className={secondaryButton}>Restore</button>
  ) : edit !== null ? (
    <>
      <button type="button" disabled={busy || !edit.trim()} onClick={() => onAccept(edit.trim())} className={primaryButton}>Accept</button>
      <button type="button" disabled={busy} onClick={() => setEdit(null)} className={secondaryButton}>Cancel</button>
    </>
  ) : (
    <>
      <button type="button" disabled={busy} onClick={() => onAccept()} className={primaryButton}>Accept</button>
      <button type="button" disabled={busy} onClick={() => setEdit(style)} className={secondaryButton}>Edit, then accept</button>
      <button type="button" disabled={busy} onClick={onReject} className={secondaryButton}>Reject</button>
    </>
  )

  return (
    <div ref={ref} className={`mt-3 rounded-control border p-3 text-body ${rejected ? 'border-rule bg-surface' : 'border-need-line bg-need-bg'} ${focused ? 'ref-arrived' : ''}`}>
      {proposal.status === 'flagged' && (
        <FlagLine payload={proposal.payload} className="mb-2" />
      )}
      {edit !== null ? (
        <textarea aria-label="Speaking style" rows={4} disabled={busy} className={textarea} value={edit} onChange={(e) => setEdit(e.target.value)} />
      ) : rejected ? (
        <p className={WRAP}>{style}</p>
      ) : (
        <p className={WRAP}><ins className="rounded-sm bg-add-strong px-px no-underline">{style}</ins></p>
      )}
      {proposal.samples.length > 0 && (
        <ul className="mt-2">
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
      <div className="mt-3 flex flex-wrap gap-2">{buttons}</div>
    </div>
  )
}
