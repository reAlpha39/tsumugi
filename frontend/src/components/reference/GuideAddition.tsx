import { useState, type JSX } from 'react'
import type { ProposalEdit, StyleGuideProposal } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { LineLink } from '../common/LineLink'
import { textarea } from '../settings/fieldStyles'
import { useReportDirty } from '../settings/useDirty'
import { toRules } from './styleGuideText'

export interface GuideAdditionProps {
  slug: string // for the #line links
  proposal: StyleGuideProposal
  leaving: boolean
  busy: boolean
  locked: boolean // the whole guide is in Edit
  error: string | null
  onAdd: (edit?: ProposalEdit) => void
  onReject: () => void
  onDirtyChange: (dirty: boolean) => void
}

/** The waiting addition above the guide. A legacy one (no rule lines) carries a whole guide text. The parent keys it by the proposal. */
export function GuideAddition({ slug, proposal, leaving, busy, locked, error, onAdd, onReject, onDirtyChange }: GuideAdditionProps): JSX.Element {
  const { rules, text, sample_line_ids: lineIds } = proposal.payload
  const legacy = !rules
  const seed = legacy ? (text ?? '') : rules.join('\n')
  const [draft, setDraft] = useState<string | null>(null)
  useReportDirty(draft !== null && draft !== seed, onDirtyChange)
  const off = busy || locked

  const edit: ProposalEdit | null = draft === null ? null : legacy ? { text: draft } : { rules: toRules(draft) }
  const empty = draft === null || (legacy ? !draft.trim() : toRules(draft).length === 0)

  return (
    <div className={`mb-5 rounded-card border border-need-line bg-need-bg p-3 text-body ${leaving ? 'ref-leaving' : ''}`}>
      {draft === null ? (
        <p className="whitespace-pre-wrap border-l-2 border-need-line pl-3 [overflow-wrap:anywhere]">{seed}</p>
      ) : (
        <textarea aria-label="Rule" rows={4} disabled={off} className={textarea} value={draft} onChange={(e) => setDraft(e.target.value)} />
      )}
      <p className="mt-2 text-meta text-muted">
        {legacy ? 'Will replace the guide.' : 'Will be added to Project rules.'}
        {proposal.note && ` Reference's note: ${proposal.note}`}
        {lineIds.length > 0 && (
          <>
            {' Lines '}
            {lineIds.map((id) => <span key={id} className="mr-1.5"><LineLink slug={slug} id={id} /></span>)}
          </>
        )}
      </p>
      {error && <p role="alert" className="mt-2 text-body text-crimson">{error}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {edit ? (
          <>
            <button type="button" disabled={off || empty} onClick={() => onAdd(edit)} className={primaryButton}>Add</button>
            <button type="button" disabled={off} onClick={() => setDraft(null)} className={secondaryButton}>Cancel</button>
          </>
        ) : (
          <>
            <button type="button" disabled={off} onClick={() => onAdd()} className={primaryButton}>Add to guide</button>
            <button type="button" disabled={off} onClick={() => setDraft(seed)} className={secondaryButton}>Edit, then add</button>
            <button type="button" disabled={off} onClick={onReject} className={secondaryButton}>Reject</button>
          </>
        )}
      </div>
    </div>
  )
}
