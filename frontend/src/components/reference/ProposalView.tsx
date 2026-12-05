import { useState, type JSX } from 'react'
import type { GlossaryOut, GlossaryProposal, ProposalEdit } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { initialEdit } from '../setup/proposalEdit'
import { GlossaryFields } from '../setup/fields/GlossaryFields'
import { useReportDirty } from '../settings/useDirty'
import { JaName } from './JaName'
import { SampleLines } from './SampleLines'

export interface ProposalViewProps {
  slug: string
  proposal: GlossaryProposal
  against: GlossaryOut | null // overlappingEntry(entries, proposal.key)
  busy: boolean
  error: string | null
  onAccept: (edit?: ProposalEdit) => void
  onReject: () => void
  onRestore: () => void
  onOpenEntry: (entryId: number) => void
  onDirtyChange: (dirty: boolean) => void
}

/** What the judge would use: its stored suggestion, else (older flags) the English a code check turned into this flag. */
// oxlint-disable-next-line react/only-export-components
export function judgeSuggestion(p: GlossaryProposal): ProposalEdit | null {
  const { suggest, english } = p.payload.judged ?? {}
  if (suggest && Object.keys(suggest).length > 0) return suggest
  return english && english !== p.payload.english ? { english } : null
}

const BTN = 'rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'
const WRAP = '[overflow-wrap:anywhere]'

function Pair({ label, children }: { label: string; children: string | JSX.Element }): JSX.Element {
  return (
    <div className="min-w-0">
      <dt className="text-meta text-muted">{label}</dt>
      <dd className={`text-[20px] font-semibold leading-[1.3] text-ink ${WRAP}`}>{children}</dd>
    </div>
  )
}

function Box({ title, children }: { title: string; children: JSX.Element[] }): JSX.Element {
  return (
    <div className="min-w-0 rounded-control border border-rule bg-surface p-3 text-body">
      <p className="text-meta text-muted">{title}</p>
      {children}
    </div>
  )
}

export function ProposalView(p: ProposalViewProps): JSX.Element {
  const { proposal, busy } = p
  const [edit, setEdit] = useState<ProposalEdit | null>(null)
  const dirty = edit !== null && JSON.stringify(edit) !== JSON.stringify(initialEdit(proposal))
  useReportDirty(dirty, p.onDirtyChange)
  const isFlagged = proposal.status === 'flagged'
  const suggestion = isFlagged ? judgeSuggestion(proposal) : null
  const judged = proposal.payload.judged
  const accept = (e?: ProposalEdit) => (e ? p.onAccept(e) : p.onAccept())
  const closeEdit = () => setEdit(null)

  const buttons = (() => {
    if (proposal.status === 'rejected') {
      return <button type="button" disabled={busy} onClick={p.onRestore} className={secondaryButton}>Restore</button>
    }
    if (edit) {
      return (
        <>
          <button type="button" disabled={busy} onClick={() => accept(edit)} className={primaryButton}>Accept</button>
          <button type="button" onClick={closeEdit} className={secondaryButton}>Cancel</button>
        </>
      )
    }
    return (
      <>
        {suggestion && <button type="button" disabled={busy} onClick={() => accept(suggestion)} className={primaryButton}>Accept suggestion</button>}
        <button type="button" disabled={busy} onClick={() => accept()} className={suggestion ? secondaryButton : primaryButton}>
          {suggestion ? 'Accept as proposed' : 'Accept'}
        </button>
        <button type="button" disabled={busy} onClick={() => setEdit(initialEdit(proposal))} className={secondaryButton}>Edit, then accept</button>
        <button type="button" disabled={busy} onClick={p.onReject} className={secondaryButton}>Reject</button>
      </>
    )
  })()

  const band = proposal.status === 'rejected' ? 'border-rule bg-surface' : isFlagged ? 'border-bad-line bg-bad-bg' : 'border-need-line bg-need-bg'
  const rule = isFlagged ? 'border-bad-line' : 'border-need-line'
  return (
    <div>
      <div className={`rounded-card border px-5 py-4 ${band}`}>
        {isFlagged && (
          <div className="mb-3">
            <p className="font-semibold text-crimson">Flagged by the judge</p>
            {judged?.gate && <p className={`mt-1 text-body ${WRAP}`}>{judged.gate}</p>}
            {judged?.reason && <p className={`mt-1 text-body ${WRAP}`}>{judged.reason}</p>}
          </div>
        )}
        <dl className="flex min-w-0 flex-wrap gap-x-10 gap-y-2">
          <Pair label="Japanese"><JaName text={proposal.key} /></Pair>
          <Pair label="English">{proposal.payload.english}</Pair>
        </dl>
        {p.error && <p role="alert" className="mt-3 text-body text-crimson">{p.error}</p>}
        {edit ? (
          <div className="mt-4 flex flex-col gap-3">
            <GlossaryFields item={proposal} edit={edit} readOnly={false} onChange={(patch) => setEdit({ ...edit, ...patch })} />
          </div>
        ) : (
          <dl className={`mt-4 flex gap-8 border-y py-2 ${rule}`}>
            <div><dt className="text-meta text-muted">Category</dt><dd className="text-body">{proposal.payload.category}</dd></div>
            <div><dt className="text-meta text-muted">Kind</dt><dd className="text-body">{proposal.payload.kind ?? 'fixed'}</dd></div>
          </dl>
        )}
        {isFlagged && !edit && (p.against || suggestion) && (
          <div className="mt-4 grid grid-cols-2 gap-3 max-[720px]:grid-cols-1">
            {p.against && (
              <Box title="Already in the glossary">
                {[
                  <p key="pair" className={WRAP}><JaName text={p.against.source_term} /> · {p.against.target_term}</p>,
                  <button key="open" type="button" onClick={() => p.onOpenEntry(p.against!.id)} className={`mt-2 ${BTN}`}>Open entry</button>,
                ]}
              </Box>
            )}
            {suggestion && (
              <Box title="The judge suggests">
                {[
                  <p key="en" className={WRAP}>{suggestion.english ?? proposal.payload.english}</p>,
                  ...(suggestion.entry_note ? [<p key="note" className={`text-muted ${WRAP}`}>{suggestion.entry_note}</p>] : []),
                ]}
              </Box>
            )}
          </div>
        )}
        <div className="mt-4 flex flex-wrap gap-2">{buttons}</div>
      </div>
      {proposal.note && (
        <div className={`mt-5 rounded-card border border-rule bg-why px-4 py-3 text-body ${WRAP}`}>
          <span className="font-medium">Why Reference proposed it.</span> {proposal.note}
        </div>
      )}
      <SampleLines key={proposal.key} slug={p.slug} params={{ source: proposal.key }} mark={{ source: [proposal.key], english: [proposal.payload.english] }} />
    </div>
  )
}
