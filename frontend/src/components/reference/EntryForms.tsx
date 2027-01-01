import { useEffect, useState, type JSX } from 'react'
import { getLineDetail } from '../../services/api'
import type { GlossaryForm, GlossaryOut, LineOut, PendingForm } from '../../types'
import { LineLink } from '../common/LineLink'
import { useReportDirty } from '../settings/useDirty'
import { stageName } from './glossaryRows'
import { markTerms } from './markTerms'
import { useFocusBox } from './useFocusBox'

const ROW = 'grid grid-cols-[28px_minmax(0,1fr)_auto] gap-x-3 gap-y-1 border-t border-rule py-2.5 first:border-t-0'
const BTN = 'rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'

interface Props {
  slug: string
  entry: GlossaryOut
  forms: PendingForm[]
  focusForm: number | undefined
  busy: boolean
  onKeep: (form: PendingForm, whenNote: string) => void
  onRollBackForm: (form: PendingForm) => void
  onRemoveForm: (form: GlossaryForm) => void
  onDirtyChange?: (dirty: boolean) => void
}

const ADDED_BY: Record<string, string> = { owner: ' · added by you', judge: ' · added by the judge', note: ' · from the note' }

function NewFormBox({ slug, form, number, focused, busy, whenNote, onWhenNote, onKeep, onRollBackForm }: Pick<Props, 'slug' | 'busy' | 'onKeep' | 'onRollBackForm'> & { form: PendingForm; number: number; focused: boolean; whenNote: string; onWhenNote: (text: string) => void }): JSX.Element {
  const [line, setLine] = useState<LineOut | null>(null)
  const ref = useFocusBox<HTMLLIElement>(focused)
  useEffect(() => {
    if (form.line_id === null) return
    let live = true
    getLineDetail(slug, form.line_id).then((detail) => live && setLine(detail.line), () => {}) // no quote when the line cannot be read
    return () => {
      live = false
    }
  }, [slug, form.line_id])
  return (
    <li ref={ref} className={`${ROW} mt-1.5 rounded-control border border-need-line bg-need-bg pr-3`}>
      <span className="pt-0.5 text-right text-body text-muted">{number}</span>
      <div className="min-w-0">
        <span className="text-pane font-medium">{form.text}</span>
        <p className="text-body text-muted">
          {stageName(form.origin)} used it{form.line_id !== null && <> on <LineLink slug={slug} id={form.line_id} /></>}.
          {form.draft_note && ` Draft's note: "${form.draft_note}"`}
        </p>
        <label className="mt-2 block text-meta text-muted">
          When should this form be used?
          <textarea
            value={whenNote}
            onChange={(e) => onWhenNote(e.target.value)}
            rows={2}
            disabled={busy}
            className="mt-1 block w-full rounded-control border border-field bg-input px-2.5 py-1.5 text-body text-ink disabled:cursor-not-allowed disabled:opacity-55"
          />
        </label>
      </div>
      <div className="flex items-start gap-1.5">
        <button
          type="button"
          disabled={busy || whenNote.trim() === ''}
          onClick={() => onKeep(form, whenNote)}
          className="rounded-control bg-indigo-solid px-2.5 py-1 text-meta text-white disabled:opacity-50"
        >
          Keep
        </button>
        <button type="button" disabled={busy} onClick={() => onRollBackForm(form)} className={BTN}>Roll back</button>
      </div>
      {line && (
        <div className="col-span-2 col-start-2 mt-1 border-l-2 border-need-line pl-3 text-body">
          <div lang="ja" className="text-muted">{line.source}</div>
          {line.translation && <div>{markTerms(line.translation, [form.text], 'mark')}</div>}
        </div>
      )}
    </li>
  )
}

/** The main form, the listed ones and each form a stage wants to add, numbered. */
export function EntryForms({ slug, entry, forms, focusForm, busy, onKeep, onRollBackForm, onRemoveForm, onDirtyChange }: Props): JSX.Element {
  const listed = entry.forms.filter((f) => f.status === 'listed')
  // Typed when-notes by form id, held here so a poll adding or removing a form keeps the others' text and the guard.
  const [notes, setNotes] = useState<Readonly<Record<number, string>>>({})
  useReportDirty(forms.some((f) => (notes[f.id] ?? '').trim() !== ''), onDirtyChange)
  return (
    <section className="mt-7">
      <h3 className="mb-1.5 text-meta text-muted">Forms</h3>
      <ol>
        <li className={ROW}>
          <span className="pt-0.5 text-right text-body text-muted">1</span>
          <div className="min-w-0">
            <span className="text-pane font-medium">{entry.target_term}</span>
            <span className="text-body text-muted"> · main</span>
            {entry.notes && <div className="text-body text-muted">{entry.notes}</div>}
          </div>
          <span />
        </li>
        {listed.map((form, i) => (
          <li key={form.id} className={ROW}>
            <span className="pt-0.5 text-right text-body text-muted">{i + 2}</span>
            <div className="min-w-0">
              <span className="text-pane font-medium">{form.text}</span>
              <span className="text-body text-muted">{ADDED_BY[form.origin] ?? ''}</span>
              {form.when_note && <div className="text-body text-muted">{form.when_note}</div>}
              {form.origin === 'judge' && form.reason && <div className="text-meta text-muted">{form.reason}</div>}
            </div>
            <button type="button" disabled={busy} onClick={() => onRemoveForm(form)} className={BTN}>Remove</button>
          </li>
        ))}
        {forms.map((form, i) => (
          <NewFormBox
            key={form.id}
            slug={slug}
            form={form}
            number={listed.length + i + 2}
            focused={form.id === focusForm}
            busy={busy}
            whenNote={notes[form.id] ?? ''}
            onWhenNote={(text) => setNotes((prev) => ({ ...prev, [form.id]: text }))}
            onKeep={onKeep}
            onRollBackForm={onRollBackForm}
          />
        ))}
      </ol>
    </section>
  )
}
