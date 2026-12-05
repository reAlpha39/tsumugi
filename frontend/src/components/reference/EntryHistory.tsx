import { useState, type JSX, type ReactNode } from 'react'
import type { AuditProposal, GlossaryOut, GlossaryProposal, PendingForm } from '../../types'
import { LineLink } from '../common/LineLink'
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

const DOT = { now: 'border-indigo-solid bg-indigo-solid', wait: 'border-ochre bg-surface', past: 'border-muted bg-surface' }

function Step({ dot, when, last = false, children }: { dot: keyof typeof DOT; when: string; last?: boolean; children: ReactNode }): JSX.Element {
  return (
    <li className="relative pb-3 pl-[22px] text-body last:pb-0">
      {!last && <span data-testid="history-line" aria-hidden="true" className="absolute -bottom-px left-[7px] top-[17px] w-px bg-rule" />}
      <span aria-hidden="true" className={`absolute left-1 top-[7px] size-[7px] rounded-full border-[1.5px] ${DOT[dot]}`} />
      <span className="block text-meta text-muted">{when}</span>
      {children}
    </li>
  )
}

function CurrentStep({ entry, origin, busy, onRollBack }: Pick<Props, 'entry' | 'busy' | 'onRollBack'> & { origin: EntryOrigin }): JSX.Element {
  if (!origin.edited) {
    return (
      <Step dot="now" when="Now">
        As accepted.{' '}
        <button
          type="button"
          disabled={busy}
          onClick={() => onRollBack(origin.proposal)}
          className="rounded-control px-1 text-meta text-indigo hover:underline disabled:opacity-50"
        >
          Roll back
        </button>
      </Step>
    )
  }
  const count = 1 + entry.forms.filter((f) => f.status === 'listed').length
  return (
    <Step dot="now" when="After it was accepted">
      {entry.kind === 'flexible'
        ? `Edited: now flexible with ${count} ${count === 1 ? 'form' : 'forms'}.`
        : <>Edited: now <b className="font-semibold">{entry.target_term}</b>, {entry.kind}.</>}
      {' Roll back is off while the entry differs from what was accepted.'}
    </Step>
  )
}

function OriginStep({ origin }: { origin: EntryOrigin }): JSX.Element {
  const [open, setOpen] = useState(false)
  const { proposal } = origin
  const english = <b className="font-semibold">{proposal.payload.english}</b>
  if (origin.by === 'audit') {
    const by = (proposal as AuditProposal).payload.accepted_by === 'judge' ? 'by the judge' : 'automatically'
    return <Step dot="past" last when={`Term audit · ${shortDate(proposal.created_at)}`}>Accepted {english}, {by}.</Step>
  }
  return (
    <Step dot="past" last when={`Reference · ${shortDate(proposal.created_at)}`}>
      Proposed {english}, {proposal.payload.kind}; accepted.
      {proposal.note && (
        <>
          {' '}
          <button
            type="button"
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
            className="rounded-control px-1 text-meta text-indigo hover:underline"
          >
            Why Reference proposed it
          </button>
          {open && <p className="mt-1 text-muted">{proposal.note}</p>}
        </>
      )}
    </Step>
  )
}

/** Newest first: a waiting new form, the entry's state now, then how it came to be. Left out without an origin. */
export function EntryHistory({ slug, entry, origin, forms, busy, onRollBack }: Props): JSX.Element | null {
  if (!origin) return null
  return (
    <section className="mt-7">
      <h3 className="mb-1.5 text-meta text-muted">History</h3>
      <ul>
        {forms.map((form) => (
          <Step key={form.id} dot="wait" when={`${stageName(form.origin)} · ${shortDate(form.created_at)}`}>
            Used the form <b className="font-semibold">{form.text}</b>
            {form.line_id !== null && <> on <LineLink slug={slug} id={form.line_id} /></>}; waiting for you.
          </Step>
        ))}
        <CurrentStep entry={entry} origin={origin} busy={busy} onRollBack={onRollBack} />
        <OriginStep origin={origin} />
      </ul>
    </section>
  )
}
