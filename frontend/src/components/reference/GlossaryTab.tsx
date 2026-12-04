import { ChevronLeft } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type JSX } from 'react'
import type { AuditProposal, EntryFlag, GlossaryBody, GlossaryForm, GlossaryOut, GlossaryProposal, PendingForm, ProposalEdit } from '../../types'
import {
  acceptProposal, ApiError, createGlossaryEntry, deleteGlossaryEntry, getAudit, getEntryFlags, getGlossary, getPendingForms, getProposals, keepGlossaryForm, rejectProposal, removeGlossaryForm, restoreProposal, rollbackProposal, updateGlossaryEntry,
} from '../../services/api'
import { useAssistantFocus } from '../assistant/assistantContext'
import { detailMessage } from '../common/errors'
import { EntryDetail } from './EntryDetail'
import { EntryEdit } from './EntryEdit'
import { GlossaryList, MOVE_MS } from './GlossaryList'
import {
  buildGlossaryRows, filterGlossaryRows, findRow, overlappingEntry, type GlossaryFilter, type GlossaryRow, type GlossaryRows, type GlossarySources,
} from './glossaryRows'
import { ProposalView } from './ProposalView'
import { useReferenceUrl, type TabProps } from './referenceUrl'
import { useLatestReply } from './useLatestReply'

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
  // A write succeeded and this tab's next load has not landed: the detail holds the item acted on, read-only.
  const [rereading, setRereading] = useState(false)
  const [held, setHeld] = useState<GlossaryRow | null>(null)
  // The message belongs to the ?item= it happened on, not to a row: a re-read may remove that row.
  const [writeError, setWriteError] = useState<{ item: string | null; text: string } | null>(null)
  if (writeError && writeError.item !== url.item) setWriteError(null)
  const [leavingId, setLeavingId] = useState<string | null>(null)
  const settled = useRef(false) // the call succeeded: the leaving row stays collapsed until the re-read lands
  // `id` null is a new term; `item` is the ?item= it was opened on, so moving elsewhere closes it.
  const [edit, setEdit] = useState<{ id: number | null; item: string | null } | null>(null)
  if (edit && edit.item !== url.item) setEdit(null)
  const [arrivedIds, setArrivedIds] = useState<ReadonlySet<string>>(new Set())
  const seenIds = useRef<Set<string> | null>(null) // null until the first load lands
  const timers = useRef<ReturnType<typeof setTimeout>[]>([])

  function markArrived(ids: string[]) {
    if (ids.length === 0) return
    setArrivedIds((prev) => new Set([...prev, ...ids]))
    timers.current.push(setTimeout(() => setArrivedIds((prev) => new Set([...prev].filter((id) => !ids.includes(id)))), ARRIVED_MS))
  }
  function endLeave() {
    if (!settled.current) return
    settled.current = false
    setLeavingId(null)
  }

  const [issueLoad, lastIssued] = useLatestReply(slug)
  const writeSeq = useRef(0) // the newest load issued when the last write succeeded: only a later one ends the re-read
  useEffect(() => {
    const apply = issueLoad()
    loadSources(slug).then(
      (next) => {
        const seq = apply()
        if (!seq) return
        const ids = allIds(buildGlossaryRows(next))
        const seen = seenIds.current
        seenIds.current = new Set(ids)
        const fresh = seen ? ids.filter((id) => !seen.has(id)) : []
        markArrived(fresh)
        setSources(next)
        setFailed(false)
        if (seq > writeSeq.current) {
          setRereading(false)
          endLeave()
        }
      },
      () => {
        const seq = apply()
        if (!seq) return
        setFailed(true)
        if (seq > writeSeq.current) {
          setRereading(false)
          endLeave()
        }
      },
    )
  }, [slug, reloadKey, retryKey, issueLoad])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])

  const rows = useMemo(() => (sources ? buildGlossaryRows(sources) : null), [sources])
  const shown = useMemo(() => (rows ? filterGlossaryRows(rows, filter, query) : null), [rows, filter, query])
  // A stale ?item= (a link, or Back after the item was settled) reads as no item; the URL is left alone.
  const linkedRow = rows ? findRow(rows, url.item) : null
  const fallbackId = shown?.waiting[0]?.id ?? shown?.live[0]?.id ?? null
  // While re-reading, an item that no longer resolves keeps the row shown before the write, not a fallback.
  const shownRow = rereading ? (linkedRow ?? held) : (linkedRow ?? (rows ? findRow(rows, fallbackId) : null))
  if (!rereading && held !== shownRow) setHeld(shownRow)
  const shownId = shownRow?.id ?? null
  const detailBusy = busy || rereading
  useAssistantFocus({ proposal_id: shownRow?.kind === 'proposal' ? shownRow.proposal.id : undefined })

  const detailError = writeError?.text ?? null

  /** One write: busy, the call, then the page and this tab re-read. A 404 or 409 means someone settled it already. */
  async function act<T>(call: () => Promise<T>, then?: (result: T) => void) {
    setBusy(true)
    setWriteError(null)
    try {
      const result = await call()
      writeSeq.current = lastIssued()
      setRereading(true)
      then?.(result)
      onChanged()
      setRetryKey((k) => k + 1)
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 409)) setRetryKey((k) => k + 1)
      if (!(err instanceof ApiError && err.status === 404)) setWriteError({ item: url.item, text: detailMessage(err, 'Could not save the change.') })
    } finally {
      setBusy(false)
    }
  }
  /** The API call and the row's leave motion run together; a refused call puts the row back at once. */
  async function leave<T>(rowId: string, call: () => Promise<T>): Promise<T> {
    setLeavingId(rowId)
    const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    try {
      const [result] = await Promise.all([call(), new Promise((r) => setTimeout(r, reduced ? 0 : MOVE_MS))])
      settled.current = true
      return result
    } catch (err) {
      setLeavingId(null)
      throw err
    }
  }
  /** The row to open once `row` leaves Waiting: the next waiting row, else the one before, else the first live row. */
  function nextAfter(row: GlossaryRow): string | null {
    const waiting = (shown?.waiting ?? []).filter((r) => r.id !== row.id)
    const at = (shown?.waiting ?? []).findIndex((r) => r.id === row.id)
    return (waiting[at] ?? waiting[at - 1] ?? shown?.live[0])?.id ?? null
  }
  const acceptRow = (row: Extract<GlossaryRow, { kind: 'proposal' }>, edit?: ProposalEdit) => {
    const next = nextAfter(row)
    return act(
      () => leave(row.id, () => acceptProposal(slug, row.proposal.id, edit)),
      (out) => {
        const entryId = out.kind === 'glossary' ? out.payload.live?.entry?.id : undefined
        onDirtyChange(false) // before setItem: the page's guard reads this at once
        if (entryId === undefined) return url.setItem(next)
        markArrived([`e${entryId}`])
        url.setItem(`e${entryId}`)
      },
    )
  }
  const rejectRow = (row: Extract<GlossaryRow, { kind: 'proposal' }>) => {
    const next = nextAfter(row)
    return act(() => leave(row.id, () => rejectProposal(slug, row.proposal.id)), () => {
      onDirtyChange(false)
      url.setItem(next)
    })
  }
  const restoreRow = (row: Extract<GlossaryRow, { kind: 'proposal' }>) =>
    act(() => restoreProposal(slug, row.proposal.id), (back) => url.setItem(`p${back.id}`))
  /** The form or flag is gone after the write, so an ?item= naming it moves to its entry. */
  const toEntry = (item: string, entryId: number) => () => {
    if (url.item !== item) return
    onDirtyChange(false) // before setItem: the page's guard reads this at once
    url.setItem(`e${entryId}`)
  }
  const keepForm = (form: PendingForm, whenNote: string) =>
    act(() => keepGlossaryForm(slug, form.id, { when_note: whenNote.trim() }), toEntry(`f${form.id}`, form.entry_id))
  const removeForm = (form: GlossaryForm | PendingForm) =>
    act(() => removeGlossaryForm(slug, form.id), 'entry_id' in form ? toEntry(`f${form.id}`, form.entry_id) : undefined)
  const dismissFlag = (flag: EntryFlag) => act(() => removeGlossaryForm(slug, flag.id), toEntry(`x${flag.id}`, flag.entry_id))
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
            leavingId={leavingId}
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
              busy={detailBusy}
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
              busy={detailBusy}
              error={detailError}
              onKeep={keepForm}
              onRollBackForm={removeForm}
              onRemoveForm={removeForm}
              onDismissFlag={dismissFlag}
              onRollBack={rollBack}
              onEdit={() => setEdit({ id: entryRow.entry.id, item: url.item })}
              onDelete={() => deleteEntry(entryRow.entry)}
            />
          ) : shownRow?.kind === 'proposal' ? (
            <ProposalView
              key={shownRow.proposal.id}
              slug={slug}
              proposal={shownRow.proposal}
              against={overlappingEntry(sources.entries, shownRow.proposal.key)}
              busy={detailBusy}
              error={detailError}
              onAccept={(e) => acceptRow(shownRow, e)}
              onReject={() => rejectRow(shownRow)}
              onRestore={() => restoreRow(shownRow)}
              onOpenEntry={(id) => url.setItem(`e${id}`)}
              onDirtyChange={onDirtyChange}
            />
          ) : (
            detailError && <p role="alert" className="text-body text-crimson">{detailError}</p>
          )}
        </section>
      </div>
    </div>
  )
}
