import { useState, type JSX } from 'react'
import type { AuditProposal, GlossaryOut, GlossaryProposal, PendingForm } from '../../types'
import { LineLink } from '../common/LineLink'
import { TimelineItem } from '../common/TimelineItem'
import { shortDate } from './dates'
import { stageName, type EntryOrigin } from './glossaryRows'

interface Props {
  slug: string
  entry: GlossaryOut
  origin: EntryOrigin | null
  forms: PendingForm[]
  busy: boolean
  onRollBack: (proposal: GlossaryProposal | AuditProposal) => void
}

function RollBack({ busy, onClick }: { busy: boolean; onClick: () => void }): JSX.Element {
  return (
    <button type="button" disabled={busy} onClick={onClick} className="ml-auto rounded-control px-1.5 py-0.5 text-meta text-indigo hover:underline disabled:opacity-50">
      Roll back
    </button>
  )
}

/** Who made the current state, as Scripts colors it: green for you, blue for an agent (the judge or the term audit). */
function acceptedByAgent(origin: EntryOrigin): boolean {
  if (origin.by === 'audit') return Boolean((origin.proposal as AuditProposal).payload.accepted_by)
  const verdict = (origin.proposal as GlossaryProposal).payload.judged?.verdict
  return verdict === 'accept' || verdict === 'edit'
}

function CurrentStep({ entry, origin, busy, onRollBack }: Pick<Props, 'entry' | 'busy' | 'onRollBack'> & { origin: EntryOrigin }): JSX.Element {
  if (!origin.edited) {
    return (
      <TimelineItem tone={acceptedByAgent(origin) ? 'indigo' : 'moss'} current title="As accepted" meta={<><span>Now</span><RollBack busy={busy} onClick={() => onRollBack(origin.proposal)} /></>} />
    )
  }
  const count = 1 + entry.forms.filter((f) => f.status === 'listed').length
  const title = entry.kind === 'flexible'
    ? `Edited: now flexible with ${count} ${count === 1 ? 'form' : 'forms'}`
    : <>Edited: now <b className="font-semibold">{entry.target_term}</b>, {entry.kind}</>
  return (
    <TimelineItem tone="moss" current title={title} meta="After it was accepted">
      <p className="text-meta text-muted">Roll back is off while the entry differs from what was accepted.</p>
    </TimelineItem>
  )
}

function OriginStep({ origin }: { origin: EntryOrigin }): JSX.Element {
  const [open, setOpen] = useState(false)
  const { proposal } = origin
  const english = <b className="font-semibold">{proposal.payload.english}</b>
  if (origin.by === 'audit') {
    const by = (proposal as AuditProposal).payload.accepted_by === 'judge' ? 'by the judge' : 'automatically'
    return <TimelineItem tone="muted" title={<>Accepted {english}, {by}</>} meta={`Term audit · ${shortDate(proposal.created_at)}`} />
  }
  return (
    <TimelineItem
      tone="muted"
      title={<>Proposed {english}, {proposal.payload.kind}; accepted</>}
      meta={`Reference · ${shortDate(proposal.created_at)}`}
      open={open}
      onToggle={proposal.note ? () => setOpen((o) => !o) : undefined}
    >
      {proposal.note && <p className="text-body text-muted">{proposal.note}</p>}
    </TimelineItem>
  )
}

/** Newest first: a waiting new form, the entry's state now, then how it came to be. Left out without an origin. */
export function EntryHistory({ slug, entry, origin, forms, busy, onRollBack }: Props): JSX.Element | null {
  if (!origin) return null
  return (
    <section className="mt-7">
      <h3 className="mb-3 text-meta font-semibold text-muted">History</h3>
      <ul className="flex flex-col">
        {forms.map((form) => (
          <TimelineItem
            key={form.id}
            tone="ochre"
            title={<>Used the form <b className="font-semibold">{form.text}</b>; waiting for you</>}
            meta={<span>{`${stageName(form.origin)} · ${shortDate(form.created_at)}`}{form.line_id !== null && <> · on <LineLink slug={slug} id={form.line_id} /></>}</span>}
          />
        ))}
        <CurrentStep entry={entry} origin={origin} busy={busy} onRollBack={onRollBack} />
        <OriginStep origin={origin} />
      </ul>
    </section>
  )
}
