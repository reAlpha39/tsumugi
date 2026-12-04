import { ChevronLeft } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type JSX } from 'react'
import type { AuditProposal, EntryFlag, GlossaryBody, GlossaryForm, GlossaryOut, GlossaryProposal, PendingForm } from '../../types'
import {
  ApiError, createGlossaryEntry, deleteGlossaryEntry, getAudit, getEntryFlags, getGlossary, getPendingForms, getProposals, keepGlossaryForm, removeGlossaryForm, rollbackProposal, updateGlossaryEntry,
} from '../../services/api'
import { useAssistantFocus } from '../assistant/assistantContext'
import { detailMessage } from '../common/errors'
import { EntryDetail } from './EntryDetail'
import { EntryEdit } from './EntryEdit'
import { GlossaryList } from './GlossaryList'
import { JaName } from './JaName'
import {
  buildGlossaryRows, filterGlossaryRows, findRow, type GlossaryFilter, type GlossaryRow, type GlossaryRows, type GlossarySources,
} from './glossaryRows'
import { useReferenceUrl, type TabProps } from './referenceUrl'

const ARRIVED_MS = 1400
const FILTERS: GlossaryFilter[] = ['all', 'waiting', 'flexible', 'edited', 'rejected']
const isFilter = (value: string | null): value is GlossaryFilter => FILTERS.some((f) => f === value)

type EntryRow = Extract<GlossaryRow, { kind: 'entry' }>

/** The live entry a row opens: its own, or the one a new form or flag belongs to. A proposal has none. */
function entryRowOf(row: GlossaryRow, rows: GlossaryRows): EntryRow | null {
  if (row.kind === 'entry') return row
  if (row.kind === 'proposal') return null
  return rows.live.find((r): r is EntryRow => r.kind === 'entry' && r.entry.id === row.entryId) ?? null
}

const allIds = (rows: GlossaryRows): string[] => [...rows.waiting, ...rows.live, ...rows.rejected].map((r) => r.id)

async function loadSources(slug: string): Promise<GlossarySources> {
  const [entries, proposals, forms, flags, audit] = await Promise.all([
    getGlossary(slug), getProposals(slug, 'glossary'), getPendingForms(slug), getEntryFlags(slug), getAudit(slug),
  ])
  return { entries, proposals: proposals.items.filter((p): p is GlossaryProposal => p.kind === 'glossary'), forms, flags, audit: audit.items }
}

export function GlossaryTab({ slug, reloadKey, onChanged, onDirtyChange }: TabProps): JSX.Element {
  const url = useReferenceUrl()
  const filter: GlossaryFilter = isFilter(url.filter) ? url.filter : 'all'
  const [sources, setSources] = useState<GlossarySources | null>(null)
  const [failed, setFailed] = useState(false)
  const [retryKey, setRetryKey] = useState(0)
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [writeError, setWriteError] = useState<{ rowId: string | null; text: string } | null>(null)
  // `id` null is a new term; `item` is the ?item= it was opened on, so moving elsewhere closes it.
  const [edit, setEdit] = useState<{ id: number | null; item: string | null } | null>(null)
  if (edit && edit.item !== url.item) setEdit(null)
  const [arrivedIds, setArrivedIds] = useState<ReadonlySet<string>>(new Set())
  const seenIds = useRef<Set<string> | null>(null) // null until the first load lands
  const timers = useRef<ReturnType<typeof setTimeout>[]>([])

  useEffect(() => {
    let live = true
    loadSources(slug).then(
      (next) => {
        if (!live) return
        const ids = allIds(buildGlossaryRows(next))
        const seen = seenIds.current
        seenIds.current = new Set(ids)
        const fresh = seen ? ids.filter((id) => !seen.has(id)) : []
        if (fresh.length > 0) {
          setArrivedIds((prev) => new Set([...prev, ...fresh]))
          timers.current.push(
            setTimeout(() => setArrivedIds((prev) => new Set([...prev].filter((id) => !fresh.includes(id)))), ARRIVED_MS),
          )
        }
        setSources(next)
        setFailed(false)
      },
      () => live && setFailed(true),
    )
    return () => {
      live = false
    }
  }, [slug, reloadKey, retryKey])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])

  const rows = useMemo(() => (sources ? buildGlossaryRows(sources) : null), [sources])
  const shown = useMemo(() => (rows ? filterGlossaryRows(rows, filter, query) : null), [rows, filter, query])
  // A stale ?item= (a link, or Back after the item was settled) reads as no item; the URL is left alone.
  const linkedRow = rows ? findRow(rows, url.item) : null
  const fallbackId = shown?.waiting[0]?.id ?? shown?.live[0]?.id ?? null
  const shownRow = linkedRow ?? (rows ? findRow(rows, fallbackId) : null)
  const shownId = shownRow?.id ?? null
  useAssistantFocus({ proposal_id: shownRow?.kind === 'proposal' ? shownRow.proposal.id : undefined })

  const detailError = writeError && writeError.rowId === shownId ? writeError.text : null

  /** One write: busy, the call, then the page and this tab re-read. A 404 or 409 means someone settled it already. */
  async function act<T>(call: () => Promise<T>, then?: (result: T) => void) {
    setBusy(true)
    setWriteError(null)
    try {
      const result = await call()
      then?.(result)
      onChanged()
      setRetryKey((k) => k + 1)
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 409)) setRetryKey((k) => k + 1)
      if (!(err instanceof ApiError && err.status === 404)) setWriteError({ rowId: shownId, text: detailMessage(err, 'Could not save the change.') })
    } finally {
      setBusy(false)
    }
  }
  const keepForm = (form: PendingForm, whenNote: string) => act(() => keepGlossaryForm(slug, form.id, { when_note: whenNote.trim() }))
  const removeForm = (form: GlossaryForm | PendingForm) => act(() => removeGlossaryForm(slug, form.id))
  const dismissFlag = (flag: EntryFlag) => act(() => removeGlossaryForm(slug, flag.id))
  const rollBack = (proposal: GlossaryProposal | AuditProposal) =>
    act(() => rollbackProposal(slug, proposal.id), (back) => proposal.kind === 'glossary' && url.setItem(`p${back.id}`))

  const editEntry = edit?.id != null ? sources?.entries.find((e) => e.id === edit.id) : undefined
  const editGone = edit?.id != null && !!sources && !editEntry
  const saveEntry = (body: GlossaryBody) =>
    act(
      () => (editEntry ? updateGlossaryEntry(slug, editEntry.id, body) : createGlossaryEntry(slug, body)),
      (saved) => {
        onDirtyChange(false) // before setItem: the page's guard reads this at once
        setEdit(null)
        if (!editEntry) url.setItem(`e${saved.id}`)
      },
    )
  const deleteEntry = (entry: GlossaryOut) => act(() => deleteGlossaryEntry(slug, entry.id), () => url.setItem(null))
  const formsChanged = () => {
    onChanged()
    setRetryKey((k) => k + 1)
  }

  const loadError = failed && (
    <div role="alert" className="flex items-center gap-3 text-body text-crimson">
      Could not load the glossary.
      <button type="button" onClick={() => setRetryKey((k) => k + 1)} className="rounded-control border border-rule px-2.5 py-1 text-meta text-ink">Retry</button>
    </div>
  )
  const entryRow = shownRow && rows && sources ? entryRowOf(shownRow, rows) : null
  if (!shown || !sources) return loadError || <p className="text-body text-muted">Loading…</p>

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      <div className="grid min-h-0 flex-1 grid-cols-[288px_minmax(0,1fr)] gap-4 xl:grid-cols-[360px_minmax(0,1fr)] max-[720px]:grid-cols-1">
        <div className={`flex min-h-0 flex-col ${url.item || edit ? 'max-[720px]:hidden' : ''}`}>
          <GlossaryList
            rows={shown}
            liveTotal={shown.live.length}
            selectedId={edit ? null : shownId}
            leavingId={null} // Task 8 sets it when an accept moves a row out of Waiting
            arrivedIds={arrivedIds}
            query={query}
            onQuery={setQuery}
            filter={filter}
            onFilter={(f) => url.setFilter(f)}
            onSelect={(id, opts) => url.setItem(id, opts)}
            onAddTerm={() => setEdit({ id: null, item: url.item })}
            addDisabled={!!edit}
          />
        </div>
        <section aria-label="Glossary detail" className={`min-w-0 rounded-card border border-rule bg-surface p-5 ${url.item || edit ? '' : 'max-[720px]:hidden'}`}>
          <button type="button" aria-label="Back to list" onClick={() => (edit ? setEdit(null) : url.setItem(null))} className="mb-2 hidden items-center gap-1 text-meta text-indigo max-[720px]:inline-flex">
            <ChevronLeft size={14} aria-hidden="true" />List
          </button>
          {editGone && <p role="alert" className="mb-3 text-body text-crimson">This entry was deleted.</p>}
          {edit && !editGone ? (
            <EntryEdit
              key={edit.id ?? 'new'}
              slug={slug}
              entry={editEntry ?? null}
              busy={busy}
              error={detailError}
              onSave={saveEntry}
              onCancel={() => setEdit(null)}
              onFormsChanged={formsChanged}
              onDirtyChange={onDirtyChange}
            />
          ) : entryRow ? (
            <EntryDetail
              slug={slug}
              entry={entryRow.entry}
              origin={entryRow.origin}
              forms={sources.forms.filter((f) => f.entry_id === entryRow.entry.id)}
              flags={sources.flags.filter((f) => f.entry_id === entryRow.entry.id)}
              focus={shownRow?.kind === 'form' ? { form: shownRow.form.id } : shownRow?.kind === 'flag' ? { flag: shownRow.flag.id } : {}}
              busy={busy}
              error={detailError}
              onKeep={keepForm}
              onRollBackForm={removeForm}
              onRemoveForm={removeForm}
              onDismissFlag={dismissFlag}
              onRollBack={rollBack}
              onEdit={() => setEdit({ id: entryRow.entry.id, item: url.item })}
              onDelete={() => deleteEntry(entryRow.entry)}
            />
          ) : (
            shownRow && <h2 className="font-semibold text-ink"><JaName text={shownRow.japanese} /></h2> // Task 8 shows the proposal
          )}
        </section>
      </div>
    </div>
  )
}
