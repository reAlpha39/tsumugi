import { useState, type JSX, type ReactNode } from 'react'
import type { AuditProposal, EntryFlag, GlossaryForm, GlossaryOut, GlossaryProposal, PendingForm } from '../../types'
import { ConfirmDelete } from './ConfirmDelete'
import { EntryFlags } from './EntryFlags'
import { EntryForms } from './EntryForms'
import { EntryHistory } from './EntryHistory'
import type { EntryOrigin } from './glossaryRows'
import { JaName } from './JaName'
import { SampleLines } from './SampleLines'

export interface EntryDetailProps {
  slug: string
  entry: GlossaryOut
  origin: EntryOrigin | null
  forms: PendingForm[] // this entry's new forms
  flags: EntryFlag[] // this entry's flags
  focus: { form?: number; flag?: number } // highlight and scroll this box into view
  busy: boolean
  onKeep: (form: PendingForm, whenNote: string) => void
  onRollBackForm: (form: PendingForm) => void
  onRemoveForm: (form: GlossaryForm) => void
  onDismissFlag: (flag: EntryFlag) => void
  onRollBack: (proposal: GlossaryProposal | AuditProposal) => void
  onEdit: () => void
  onDelete: () => void
  onDirtyChange: (dirty: boolean) => void
  /** Shown under the category strip (Characters: Belongs to); it reports its unsaved text through the callback. */
  extra?: (onDirtyChange: (dirty: boolean) => void) => ReactNode
}

const BTN = 'rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'
const H3 = 'mb-1.5 text-meta text-muted'

function Pair({ label, children, lang }: { label: string; children: string | JSX.Element; lang?: string }): JSX.Element {
  return (
    <div className="min-w-0">
      <dt className="text-meta text-muted">{label}</dt>
      <dd lang={lang} className="text-[20px] font-semibold leading-[1.3] text-ink [overflow-wrap:anywhere]">{children}</dd>
    </div>
  )
}

export function EntryDetail(p: EntryDetailProps): JSX.Element {
  const { entry } = p
  // Edit would replace this view and drop a typed when-note, or what `extra` holds. A person row has `extra` and no new forms, so one flag does.
  const [typed, setTyped] = useState(false)
  const report = (dirty: boolean) => {
    setTyped(dirty)
    p.onDirtyChange(dirty)
  }
  const hints = entry.forms.filter((f) => f.status === 'suggested')
  const sampleForms = [entry.target_term, ...entry.forms.filter((f) => f.status === 'listed').map((f) => f.text)]
  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <dl className="flex min-w-0 flex-wrap gap-x-10 gap-y-2">
          <Pair label="Japanese"><JaName text={entry.source_term} /></Pair>
          <Pair label="English">{entry.target_term}</Pair>
        </dl>
        <div className="flex shrink-0 gap-2">
          <button type="button" disabled={p.busy || typed} onClick={p.onEdit} className={BTN}>Edit</button>
          <ConfirmDelete key={entry.id} disabled={p.busy} onConfirm={p.onDelete} />
        </div>
      </div>
      <dl className="mt-4 flex gap-8 border-y border-rule py-2">
        <div><dt className="text-meta text-muted">Category</dt><dd className="text-body">{entry.category}</dd></div>
        <div><dt className="text-meta text-muted">Kind</dt><dd className="text-body">{entry.kind}</dd></div>
      </dl>
      {p.extra && <div className="mt-3">{p.extra(report)}</div>}
      <EntryFlags slug={p.slug} flags={p.flags} focusFlag={p.focus.flag} busy={p.busy} onDismiss={p.onDismissFlag} />
      {entry.kind === 'flexible' || p.forms.length > 0 ? (
        <EntryForms
          key={entry.id} // typed when-notes belong to one entry
          slug={p.slug} entry={entry} forms={p.forms} focusForm={p.focus.form} busy={p.busy}
          onKeep={p.onKeep} onRollBackForm={p.onRollBackForm} onRemoveForm={p.onRemoveForm}
          onDirtyChange={report}
        />
      ) : (
        <section className="mt-7">
          <h3 className={H3}>Note</h3>
          <p className="text-body">{entry.notes || <span className="text-muted">none</span>}</p>
        </section>
      )}
      {hints.length > 0 && (
        <section className="mt-7">
          <h3 className={H3}>Hints</h3>
          <ul>
            {hints.map((hint) => (
              <li key={hint.id} className="flex items-center justify-between gap-3 border-t border-rule py-2 text-body first:border-t-0">
                {hint.text}
                <button type="button" disabled={p.busy} onClick={() => p.onRemoveForm(hint)} className={BTN}>Remove</button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <SampleLines key={entry.source_term} slug={p.slug} params={{ source: entry.source_term }} mark={{ source: [entry.source_term], english: sampleForms }} />
      <EntryHistory slug={p.slug} entry={entry} origin={p.origin} forms={p.forms} busy={p.busy} onRollBack={p.onRollBack} />
    </div>
  )
}
