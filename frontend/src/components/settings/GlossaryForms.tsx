import { useEffect, useState } from 'react'
import { addGlossaryForm, ApiError, getTermNotes, keepGlossaryForm, removeGlossaryForm, updateGlossaryForm } from '../../services/api'
import type { GlossaryForm, GlossaryOut, PendingForm, TermNoteOut } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { input, textarea } from './fieldStyles'
import { useReportDirty } from './useDirty'

export function GlossaryForms({ slug, entry, onChanged, onDirtyChange }: { slug: string; entry: GlossaryOut; onChanged: () => void; onDirtyChange?: (dirty: boolean) => void }) {
  const [notes, setNotes] = useState<TermNoteOut[]>([])
  const [values, setValues] = useState<Record<number, string>>({})
  const [text, setText] = useState('')
  const [whenNote, setWhenNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [busy, setBusy] = useState<number | 'add' | null>(null)

  useEffect(() => {
    let current = true
    getTermNotes(slug, entry.id).then(
      (termNotes) => {
        if (!current) return
        setNotes(termNotes)
      },
      (err) => current && setError(detailMessage(err, 'Could not load glossary notes.')),
    )
    return () => { current = false }
  }, [slug, entry.id, refresh])

  const saveNote = async (form: GlossaryForm) => {
    setBusy(form.id)
    setError(null)
    try {
      await updateGlossaryForm(slug, form.id, { when_note: values[form.id] ?? form.when_note })
      setValues((prev) => { const next = { ...prev }; delete next[form.id]; return next })
      setRefresh((n) => n + 1)
      onChanged()
    } catch (err) {
      setError(detailMessage(err, 'Could not save the form note.'))
    } finally {
      setBusy(null)
    }
  }

  const add = async () => {
    setBusy('add')
    setError(null)
    try {
      await addGlossaryForm(slug, entry.id, { text, when_note: whenNote })
      setText('')
      setWhenNote('')
      setRefresh((n) => n + 1)
      onChanged()
    } catch (err) {
      setError(detailMessage(err, 'Could not add the form.'))
    } finally {
      setBusy(null)
    }
  }

  const keep = async (form: PendingForm) => {
    setBusy(form.id)
    setError(null)
    try {
      await keepGlossaryForm(slug, form.id, { when_note: values[form.id] ?? form.when_note })
      setValues((prev) => { const next = { ...prev }; delete next[form.id]; return next })
      setRefresh((n) => n + 1)
      onChanged()
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        onChanged()
        setError('That form was already removed.')
      } else setError(detailMessage(err, 'Could not keep the form.'))
    } finally {
      setBusy(null)
    }
  }

  const remove = async (form: GlossaryForm) => {
    setBusy(form.id)
    setError(null)
    try {
      await removeGlossaryForm(slug, form.id)
      setValues((prev) => { const next = { ...prev }; delete next[form.id]; return next })
      setRefresh((n) => n + 1)
      onChanged()
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        onChanged()
        setError('That form was already removed.')
      } else setError(detailMessage(err, 'Could not remove the form.'))
    } finally {
      setBusy(null)
    }
  }

  const forms = entry.forms
  const dirty = !!text || !!whenNote || forms.some((form) => values[form.id] !== undefined && values[form.id] !== form.when_note)
  useReportDirty(dirty, onDirtyChange)
  return (
    <section aria-label={`Forms for ${entry.source_term}`} className="mt-2 space-y-2 rounded-card border border-rule bg-surface p-3">
      <h3 className="text-body font-medium">Forms for {entry.source_term}</h3>
      <ul className="space-y-2">
        <li className="flex flex-wrap items-center gap-2">
          <span className="min-w-24 font-medium">{entry.target_term}</span>
          <label className="min-w-0 flex-1 text-meta text-muted">When to use {entry.target_term}
            <textarea rows={3} className={textarea} aria-label={`When to use ${entry.target_term}`} value={entry.notes} readOnly />
          </label>
        </li>
        {notes.map((note) => <li key={`${note.line_id}-${note.created_at}`} className="text-meta text-muted">Line {note.line_id}: {note.note}</li>)}
        {forms.map((form) => (
          <li key={form.id} className="flex flex-wrap items-end gap-2">
            <span className="min-w-24 font-medium">{form.text}</span>
            {form.status === 'pending' && <span className="rounded-full border border-rule px-2 py-0.5 text-meta text-muted">Pending</span>}
            <label className="min-w-0 flex-1 text-meta text-muted">When to use {form.text}
              <textarea rows={3} className={textarea} aria-label={`When to use ${form.text}`} disabled={busy === form.id} value={values[form.id] ?? form.when_note} onChange={(event) => setValues((prev) => ({ ...prev, [form.id]: event.target.value }))} />
            </label>
            {form.status === 'pending' && <BusyButton className={secondaryButton} disabled={busy !== null} onClick={() => keep(form as PendingForm)}>Keep {form.text}</BusyButton>}
            {form.status === 'listed' && <BusyButton className={secondaryButton} disabled={busy !== null} onClick={() => saveNote(form)}>Save note</BusyButton>}
            <BusyButton className={secondaryButton} aria-label={`Remove ${form.text}`} disabled={busy !== null} onClick={() => remove(form)}>Remove</BusyButton>
          </li>
        ))}
      </ul>
      <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
        <label className="text-meta text-muted">New form<input className={input} aria-label="New form" disabled={busy === 'add'} value={text} onChange={(event) => setText(event.target.value)} /></label>
        <label className="text-meta text-muted">When to use new form<textarea rows={3} className={textarea} aria-label="When to use new form" disabled={busy === 'add'} value={whenNote} onChange={(event) => setWhenNote(event.target.value)} /></label>
        <BusyButton className={secondaryButton} disabled={busy !== null || !text.trim()} onClick={add}>Add form</BusyButton>
      </div>
      {error && <p role="alert" className="text-crimson">{error}</p>}
    </section>
  )
}
