import { useState, type JSX } from 'react'
import type { ContextProposal, ProposalEdit } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { textarea } from '../settings/fieldStyles'
import { useReportDirty } from '../settings/useDirty'

/** The sentence the server puts before every Context text (`style_guide_text.CONTEXT_OPENING`). */
const CONTEXT_OPENING = 'This is the English localization of a fictional Japanese visual novel.'

export interface GuideContextProps {
  proposal: ContextProposal
  leaving: boolean
  busy: boolean
  locked: boolean // the whole guide is in Edit
  onAccept: (edit?: ProposalEdit) => void
  onReject: () => void
  onDirtyChange: (dirty: boolean) => void
}

/** The waiting new Context line above the guide: the old text struck, the new one after the fixed opening. The parent keys it by the proposal. */
export function GuideContext({ proposal, leaving, busy, locked, onAccept, onReject, onDirtyChange }: GuideContextProps): JSX.Element {
  const { text, replaces } = proposal.payload
  const [draft, setDraft] = useState<string | null>(null)
  useReportDirty(draft !== null && draft !== text, onDirtyChange)
  const off = busy || locked

  return (
    <div className={`mb-5 rounded-card border border-need-line bg-need-bg p-3 text-body ${leaving ? 'ref-leaving' : ''}`}>
      <p className="mb-2 text-meta font-semibold text-muted">Context</p>
      {draft === null ? (
        <div className="flex flex-col gap-1">
          {replaces && <p className="whitespace-pre-wrap rounded bg-crimson-tint px-1.5 py-0.5 text-crimson line-through [overflow-wrap:anywhere]">{replaces}</p>}
          <p className="whitespace-pre-wrap rounded bg-moss-tint px-1.5 py-0.5 text-moss-ink [overflow-wrap:anywhere]">{`${CONTEXT_OPENING} ${text}`}</p>
        </div>
      ) : (
        <textarea aria-label="Context" rows={4} disabled={off} className={textarea} value={draft} onChange={(e) => setDraft(e.target.value)} />
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {draft === null ? (
          <>
            <button type="button" disabled={off} onClick={() => onAccept()} className={primaryButton}>Accept</button>
            <button type="button" disabled={off} onClick={() => setDraft(text)} className={secondaryButton}>Edit then accept</button>
            <button type="button" disabled={off} onClick={onReject} className={secondaryButton}>Reject</button>
          </>
        ) : (
          <>
            <button type="button" disabled={off || !draft.trim()} onClick={() => onAccept({ text: draft })} className={primaryButton}>Accept</button>
            <button type="button" disabled={off} onClick={() => setDraft(null)} className={secondaryButton}>Cancel</button>
          </>
        )}
      </div>
    </div>
  )
}
