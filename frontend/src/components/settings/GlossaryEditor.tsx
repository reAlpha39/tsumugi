import { useEffect, useRef, useState } from 'react'
import { createGlossaryEntry, deleteGlossaryEntry, getGlossary, updateGlossaryEntry } from '../../services/api'
import { useAssistantChanges } from '../assistant/assistantContext'
import type { GlossaryBody, GlossaryCategory, GlossaryKind, GlossaryOut } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { control, input, textarea } from './fieldStyles'
import { useReportDirty } from './useDirty'
import { GlossaryForms } from './GlossaryForms'

const CATEGORIES: GlossaryCategory[] = ['location', 'item', 'concept', 'other']

/** A row as typed, and `saved`, the term as the server holds it (null until a new row is first saved). */
interface Row extends GlossaryBody {
  key: number
  saved: GlossaryOut | null
  busy: boolean
  error: string | null
  justSaved: boolean
  expanded: boolean
  formsDirty: boolean
  excludedPhrases: string
}

const fieldsOf = ({ source_term, target_term, category, notes, kind }: GlossaryOut): GlossaryBody => ({ source_term, target_term, category, notes, kind })

const EMPTY: GlossaryBody = { source_term: '', target_term: '', category: 'other', notes: '', kind: 'fixed' }

const rowOf = (key: number, fields: GlossaryBody, saved: GlossaryOut | null): Row => ({ key, ...fields, saved, busy: false, error: null, justSaved: false, expanded: false, formsDirty: false, excludedPhrases: (saved?.source_exclusions ?? []).join('\n') })

const toBody = ({ source_term, target_term, category, notes, kind, excludedPhrases }: Row): GlossaryBody => ({ source_term, target_term, category, notes, kind, source_exclusions: [...new Set(excludedPhrases.split('\n').map((phrase) => phrase.trim()).filter(Boolean))] })

function isRowDirty(row: Row): boolean {
  if (row.excludedPhrases !== (row.saved?.source_exclusions ?? []).join('\n')) return true
  if (row.saved) {
    const saved = fieldsOf(row.saved)
    return (
      row.source_term !== saved.source_term ||
      row.target_term !== saved.target_term ||
      row.category !== saved.category ||
      row.notes !== saved.notes ||
      row.kind !== saved.kind
    )
  }
  return (
    row.source_term !== EMPTY.source_term ||
    row.target_term !== EMPTY.target_term ||
    row.category !== EMPTY.category ||
    row.notes !== EMPTY.notes ||
    row.kind !== EMPTY.kind
  )
}

/**
 * The glossary of the project, one row per term. A row saves on its own and changes only itself, so what is typed
 * in the other rows stays; after a save it shows what the server kept.
 */
export function GlossaryEditor({
  slug,
  onDirtyChange,
  onCountChange,
}: {
  slug: string
  onDirtyChange?: (dirty: boolean) => void
  onCountChange?: (count: number) => void
}) {
  const nextKey = useRef(0)
  const formReads = useRef(new Map<number, number>())
  const [rows, setRows] = useState<Row[]>([])
  const [loadError, setLoadError] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [reads, setReads] = useState(0)

  useEffect(() => {
    let current = true
    getGlossary(slug).then(
      (entries) => {
        if (!current) return
        setRows((previous) => previous.some((row) => isRowDirty(row) || row.formsDirty)
          ? previous
          : entries.map((e) => rowOf(nextKey.current++, fieldsOf(e), e)))
        setLoaded(true)
      },
      (err) => current && setLoadError(detailMessage(err, 'Could not load the glossary.')),
    )
    return () => {
      current = false
    }
  }, [slug, reads])

  const savedCount = rows.filter((r) => r.saved !== null).length
  useEffect(() => {
    if (loaded) {
      onCountChange?.(savedCount)
    }
  }, [loaded, savedCount, onCountChange])

  const dirty = rows.some((row) => isRowDirty(row) || row.formsDirty)
  useReportDirty(dirty, onDirtyChange)
  // An assistant change is read only while nothing is typed here: an unsaved edit is never replaced.
  useAssistantChanges(() => {
    if (!dirty) setReads((n) => n + 1)
  })

  const patchRow = (key: number, patch: Partial<Row>) => setRows((prev) => prev.map((row) => (row.key === key ? { ...row, ...patch } : row)))
  const edit = (key: number, patch: Partial<GlossaryBody>) => patchRow(key, { ...patch, justSaved: false })

  const refreshForms = async (row: Row) => {
    const sequence = (formReads.current.get(row.key) ?? 0) + 1
    formReads.current.set(row.key, sequence)
    try {
      const entries = await getGlossary(slug)
      if (formReads.current.get(row.key) !== sequence) return
      const saved = entries.find((entry) => entry.id === row.saved?.id)
      if (saved) setRows((previous) => previous.map((current) =>
        current.key === row.key && current.saved
          ? { ...current, saved: { ...current.saved, forms: saved.forms } }
          : current,
      ))
    } catch (err) {
      if (formReads.current.get(row.key) === sequence) patchRow(row.key, { error: detailMessage(err, 'Could not refresh the forms.') })
    }
  }

  const add = () => {
    const key = nextKey.current++
    setRows((prev) => [...prev, rowOf(key, EMPTY, null)])
  }

  const save = async (row: Row) => {
    patchRow(row.key, { busy: true, error: null, justSaved: false })
    const body = toBody(row)
    try {
      const saved = row.saved ? await updateGlossaryEntry(slug, row.saved.id, body) : await createGlossaryEntry(slug, body)
      patchRow(row.key, { ...fieldsOf(saved), saved, busy: false, justSaved: true, excludedPhrases: (saved.source_exclusions ?? []).join('\n') })
    } catch (err) {
      patchRow(row.key, { busy: false, error: detailMessage(err, 'Could not save the term.') })
    }
  }

  const remove = async (key: number, id: number) => {
    patchRow(key, { busy: true, error: null })
    try {
      await deleteGlossaryEntry(slug, id)
      setRows((prev) => prev.filter((row) => row.key !== key))
    } catch (err) {
      patchRow(key, { busy: false, error: detailMessage(err, 'Could not delete the term.') })
    }
  }

  return (
    <div className="@container">
      {loadError && (
        <p role="alert" className="mb-2 text-crimson">
          {loadError}
        </p>
      )}
      <table className="w-full text-left @max-[760px]:block">
        <thead className="text-meta text-muted @max-[760px]:hidden">
          <tr>
            <th className="py-1 pr-2 font-medium">Japanese</th>
            <th className="py-1 pr-2 font-medium">English</th>
            <th className="py-1 pr-2 font-medium">Category</th>
            <th className="py-1 pr-2 font-medium">Kind</th>
            <th className="py-1 pr-2 font-medium">Notes</th>
            <th />
          </tr>
        </thead>
        {rows.map((row, i) => {
          const n = i + 1
          const savedId = row.saved?.id
          return (
            <tbody key={row.key} className="border-t border-rule @max-[760px]:block">
              <tr className="align-top @max-[760px]:grid @max-[760px]:grid-cols-6">
                <td className="py-2 pr-2 @max-[760px]:col-span-3 @max-[760px]:min-w-0">
                  <input aria-label={`Term ${n} Japanese`} className={input} value={row.source_term} onChange={(e) => edit(row.key, { source_term: e.target.value })} />
                </td>
                <td className="py-2 pr-2 @max-[760px]:col-span-3 @max-[760px]:min-w-0">
                  <input aria-label={`Term ${n} English`} className={input} value={row.target_term} onChange={(e) => edit(row.key, { target_term: e.target.value })} />
                </td>
                <td className="w-32 py-2 pr-2 @max-[760px]:col-span-2 @max-[760px]:w-auto @max-[760px]:min-w-0">
                  <select
                    aria-label={`Term ${n} category`}
                    className={`${control} w-full`}
                    value={row.category}
                    onChange={(e) => edit(row.key, { category: e.target.value as GlossaryCategory })}
                  >
                    {CATEGORIES.map((category) => (
                      <option key={category} value={category}>
                        {category}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="w-28 py-2 pr-2 @max-[760px]:col-span-2 @max-[760px]:min-w-0">
                  <select aria-label={`Term ${n} kind`} className={`${control} w-full`} value={row.kind} onChange={(e) => edit(row.key, { kind: e.target.value as GlossaryKind })}>
                    <option value="fixed">Fixed</option>
                    <option value="flexible">Flexible</option>
                  </select>
                </td>
                <td className="py-2 pr-2 @max-[760px]:col-span-2 @max-[760px]:min-w-0">
                  <input aria-label={`Term ${n} notes`} className={input} value={row.notes} onChange={(e) => edit(row.key, { notes: e.target.value })} />
                </td>
                <td className="py-2 @max-[760px]:col-span-2">
                  <div className="flex items-center gap-2">
                    <BusyButton className={primaryButton} aria-label={`Save term ${n}`} disabled={row.busy || (row.formsDirty && row.kind !== row.saved?.kind)} onClick={() => save(row)}>
                      Save
                    </BusyButton>
                    {savedId !== undefined && (
                      <BusyButton className={secondaryButton} aria-label={`Delete term ${n}`} disabled={row.busy || row.formsDirty} onClick={() => remove(row.key, savedId)}>
                        Delete
                      </BusyButton>
                    )}
                    {row.justSaved && <span role="status">Saved</span>}
                  </div>
                </td>
              </tr>
              {row.saved && row.saved.kind === 'flexible' && (
                <tr className="@max-[760px]:block">
                  <td colSpan={6} className="pb-2 @max-[760px]:block">
                    <button type="button" className={secondaryButton} aria-expanded={row.expanded} disabled={row.formsDirty} aria-label={`${row.expanded ? 'Hide' : 'Show'} forms for term ${n}`} onClick={() => patchRow(row.key, { expanded: !row.expanded })}>
                      {row.expanded ? 'Hide forms' : 'Show forms'}
                    </button>
                    {row.expanded && <GlossaryForms slug={slug} entry={row.saved} onDirtyChange={(formsDirty) => patchRow(row.key, { formsDirty })} onChanged={() => void refreshForms(row)} />}
                  </td>
                </tr>
              )}
              <tr className="@max-[760px]:block">
                <td colSpan={6} className="pb-2 @max-[760px]:block">
                  <label className="block text-sm text-muted">
                    Excluded phrases
                    <textarea aria-label={`Term ${n} excluded phrases`} className={`${textarea} mt-1`} rows={2} value={row.excludedPhrases} onChange={(e) => patchRow(row.key, { excludedPhrases: e.target.value, justSaved: false })} />
                  </label>
                  <p className="text-sm text-muted">Ignore this term inside these longer Japanese phrases, one per line.</p>
                </td>
              </tr>
              {row.error && (
                <tr className="@max-[760px]:block">
                  <td colSpan={6} className="pb-2 @max-[760px]:block">
                    <p role="alert" className="text-crimson">
                      {row.error}
                    </p>
                  </td>
                </tr>
              )}
            </tbody>
          )
        })}
      </table>
      <div className="mt-3">
        <button type="button" className={secondaryButton} onClick={add}>
          Add term
        </button>
      </div>
    </div>
  )
}
