import { useEffect, useState, type JSX } from 'react'
import { Link } from 'react-router'
import { ApiError, getGlossary, getPendingForms, getTermNotes, keepGlossaryForm, removeGlossaryForm } from '../../services/api'
import { STAGE_LABELS, type GlossaryForm, type GlossaryOut, type PendingForm, type PromptStage, type TermNoteOut } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { HintRow, JudgeAddedNote } from '../common/JudgeForms'

const isJudgeForm = (form: GlossaryForm) => form.status === 'suggested' || (form.origin === 'judge' && form.status === 'listed')

export function PendingForms({ slug, onCountChange }: { slug: string; onCountChange?: (count: number) => void }): JSX.Element {
  const [forms, setForms] = useState<PendingForm[]>([])
  const [glossary, setGlossary] = useState<GlossaryOut[]>([])
  const [notes, setNotes] = useState<Record<number, TermNoteOut[]>>({})
  const [whenNotes, setWhenNotes] = useState<Record<number, string>>({})
  const [busyId, setBusyId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)

  const refresh = async (current: () => boolean = () => true) => {
    const [next, allEntries] = await Promise.all([getPendingForms(slug), getGlossary(slug)])
    // Draft's notes are shown for any entry that has them: on a fixed entry they say it may need another English.
    const withNotes = allEntries.filter((entry) => entry.note_count > 0)
    const entryIds = [...new Set([...next.map((form) => form.entry_id), ...withNotes.map((entry) => entry.id)])]
    const entries = await Promise.all(entryIds.map(async (id) => [id, await getTermNotes(slug, id)] as const))
    if (!current()) return
    setForms(next)
    setGlossary(allEntries)
    setNotes(Object.fromEntries(entries))
    onCountChange?.(next.length)
    setLoaded(true)
  }

  useEffect(() => {
    let current = true
    void refresh(() => current).catch(() => { if (current) { setError('Could not load pending forms.'); setLoaded(true) } })
    return () => { current = false }
    // Refresh on project change; the count callback is a stable state setter.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug])

  // One path for every change to a form: a 404 means another tab already removed it, so the list refreshes instead of failing.
  const act = async (id: number, run: () => Promise<unknown>) => {
    setBusyId(id)
    setError(null)
    try {
      await run()
      await refresh()
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        try { await refresh() } catch { setError('Could not refresh pending forms.') }
      } else {
        setError(err instanceof Error ? err.message : 'Could not update the form.')
      }
    } finally {
      setBusyId(null)
    }
  }

  const actOnForm = (form: PendingForm, action: 'keep' | 'remove') => {
    if (action === 'remove') return act(form.id, () => removeGlossaryForm(slug, form.id))
    const when_note = whenNotes[form.id]?.trim() ?? ''
    if (!when_note) return
    return act(form.id, () => keepGlossaryForm(slug, form.id, { when_note }))
  }

  // Rolling back a judge-added form or removing a hint is the same delete as rolling back a pending form.
  const removeJudgeForm = (form: GlossaryForm) => act(form.id, () => removeGlossaryForm(slug, form.id))

  if (!loaded) return <p className="text-body text-muted">Loading pending forms…</p>
  if (error && forms.length === 0 && glossary.length === 0) return <p role="alert" className="text-body text-crimson">{error}</p>

  const grouped = new Map<number, PendingForm[]>()
  for (const entry of glossary) if ((notes[entry.id] ?? []).length || entry.forms.some(isJudgeForm)) grouped.set(entry.id, [])
  for (const form of forms) grouped.set(form.entry_id, [...(grouped.get(form.entry_id) ?? []), form])

  return (
    <section aria-label="Pending glossary forms" className="flex min-h-0 flex-col gap-3 overflow-y-auto">
      {error && <p role="alert" className="text-body text-crimson">{error}</p>}
      {forms.length === 0 && grouped.size === 0 && <p className="text-body text-muted">No pending forms.</p>}
      {[...grouped].map(([entryId, entryForms]) => {
        const entry = glossary.find((item) => item.id === entryId)
        const first = entryForms[0] ?? { source_term: entry!.source_term, main_form: entry!.target_term }
        const judgeForms = entry?.forms.filter(isJudgeForm) ?? []
        const entryNotes = [...(notes[entryId] ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at))
        return (
          <Card as="section" role="article" aria-label={`${first.source_term} glossary forms`} key={entryId} className="min-w-0 p-4">
            <div className="min-w-0">
              <h2 lang="ja" className="break-words text-pane font-semibold [overflow-wrap:anywhere]">{first.source_term}</h2>
              <p className="mt-1 break-words text-meta text-muted [overflow-wrap:anywhere]">Main form: {first.main_form}</p>
              {entry?.kind === 'fixed' && <p className="mt-1 text-meta text-muted">Fixed entry: make it flexible in Settings &gt; Glossary to give it more forms.</p>}
            </div>
            <div className="mt-3 flex flex-col gap-3">
              {entryForms.map((form) => (
                <div key={form.id} className="min-w-0 rounded-control border border-rule bg-paper p-3">
                  <p className="break-words text-body font-medium [overflow-wrap:anywhere]">New form: {form.text}</p>
                  <dl className="mt-2 grid min-w-0 gap-2 text-body sm:grid-cols-2">
                    <div className="min-w-0"><dt className="text-meta text-muted">Stage</dt><dd className="break-words [overflow-wrap:anywhere]">{STAGE_LABELS[form.origin as PromptStage] ?? form.origin}</dd></div>
                    <div className="min-w-0"><dt className="text-meta text-muted">Reason</dt><dd className="break-words [overflow-wrap:anywhere]">{form.reason}</dd></div>
                    {form.draft_note && <div className="min-w-0 sm:col-span-2"><dt className="text-meta text-muted">Draft note</dt><dd className="break-words [overflow-wrap:anywhere]">{form.draft_note}</dd></div>}
                  </dl>
                  {form.line_id !== null && <Link className="mt-2 inline-block text-meta text-indigo underline" to={`/p/${slug}/lines?line=${form.line_id}`}>#{form.line_id}</Link>}
                  <div className="mt-3 flex min-w-0 flex-col gap-2">
                    <label htmlFor={`form-when-${form.id}`} className="text-meta text-muted">When should this form be used?</label>
                    <textarea id={`form-when-${form.id}`} required rows={2} value={whenNotes[form.id] ?? ''}
                      onChange={(event) => setWhenNotes((prev) => ({ ...prev, [form.id]: event.target.value }))}
                      className="w-full min-w-0 rounded-control border border-rule bg-input px-3 py-1.5 text-body" />
                    <div className="flex flex-wrap gap-2">
                      <BusyButton className={secondaryButton} disabled={busyId !== null || !(whenNotes[form.id] ?? '').trim()} onClick={() => void actOnForm(form, 'keep')}>Keep</BusyButton>
                      <BusyButton className={secondaryButton} disabled={busyId !== null} onClick={() => void actOnForm(form, 'remove')}>Roll back</BusyButton>
                    </div>
                  </div>
                </div>
              ))}
            </div>
            {judgeForms.length > 0 && (
              <div className="mt-4 border-t border-rule pt-3">
                <h3 className="text-meta font-medium text-muted">From the judge</h3>
                <ul className="mt-2 flex min-w-0 flex-col gap-2">
                  {judgeForms.map((form) => form.status === 'suggested'
                    ? <HintRow key={form.id} form={form} busy={busyId !== null} onRemove={() => removeJudgeForm(form)} />
                    : (
                      <li key={form.id} className="flex min-w-0 flex-wrap items-baseline gap-2">
                        <span className="min-w-0 break-words text-body font-medium [overflow-wrap:anywhere]">{form.text}</span>
                        <BusyButton className={secondaryButton} aria-label={`Roll back ${form.text}`} disabled={busyId !== null} onClick={() => removeJudgeForm(form)}>Roll back</BusyButton>
                        <JudgeAddedNote slug={slug} form={form} />
                      </li>
                    ))}
                </ul>
              </div>
            )}
            {entryNotes.length > 0 && (
              <div className="mt-4 border-t border-rule pt-3">
                <h3 className="text-meta font-medium text-muted">Draft notes</h3>
                <ul className="mt-2 flex min-w-0 flex-col gap-2 pl-5">
                  {entryNotes.map((note) => <li key={note.line_id} className="min-w-0 break-words text-body [overflow-wrap:anywhere]">{note.note}</li>)}
                </ul>
              </div>
            )}
          </Card>
        )
      })}
    </section>
  )
}
