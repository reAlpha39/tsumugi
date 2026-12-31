import { ChevronLeft } from 'lucide-react'
import { useMemo, useRef, useState, type JSX } from 'react'
import { NoticeBox } from '../common/NoticeBox'
import { secondaryButton } from '../common/buttons'
import type { AuditProposal, EntryFlag, GlossaryBody, GlossaryForm, GlossaryOut, GlossaryProposal, PendingForm, ProposalEdit } from '../../types'
import {
  acceptProposal, createGlossaryEntry, deleteGlossaryEntry, getAudit, getEntryFlags, getGlossary, getPendingForms, getProposals, keepGlossaryForm, rejectProposal, removeGlossaryForm, restoreProposal, rollbackProposal, updateGlossaryEntry,
} from '../../services/api'
import { useAssistantFocus } from '../assistant/assistantContext'
import { EntryDetail } from './EntryDetail'
import { EntryEdit } from './EntryEdit'
import { GlossaryList } from './GlossaryList'
import {
  buildGlossaryRows, filterGlossaryRows, findRow, overlappingEntry, type GlossaryFilter, type GlossaryRow, type GlossaryRows, type GlossarySources,
} from './glossaryRows'
import { ProposalView } from './ProposalView'
import { useReferenceUrl, type TabProps } from './referenceUrl'
import { useHeldRow, useTabData } from './useTabData'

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

/**
 * The tab's loader. The audit is read only for each entry's origin, so only its accepted proposals; an origin changes
 * only when an entry appears or goes away, so it is read again only then, not on every poll.
 */
function useSourcesLoader(): (slug: string) => Promise<GlossarySources> {
  const cache = useRef<{ entryIds: string; audit: AuditProposal[] } | null>(null)
  return async (slug) => {
    const [entries, proposals, forms, flags] = await Promise.all([
      getGlossary(slug), getProposals(slug, 'glossary'), getPendingForms(slug), getEntryFlags(slug),
    ])
    const entryIds = entries.map((e) => e.id).sort((a, b) => a - b).join(',')
    const audit = cache.current?.entryIds === entryIds ? cache.current.audit : (await getAudit(slug, 'accepted')).items
    cache.current = { entryIds, audit }
    return { entries, proposals: proposals.items.filter((p): p is GlossaryProposal => p.kind === 'glossary'), forms, flags, audit }
  }
}

export function GlossaryTab({ slug, reloadKey, onChanged, onDirtyChange }: TabProps): JSX.Element {
  const url = useReferenceUrl()
  const filter: GlossaryFilter = isFilter(url.filter) ? url.filter : 'all'
  const [query, setQuery] = useState('')
  // `id` null is a new term; `item` is the ?item= it was opened on, so moving elsewhere closes it.
  const [edit, setEdit] = useState<{ id: number | null; item: string | null } | null>(null)
  if (edit && edit.item !== url.item) setEdit(null)
  // The row whose detail holds unsaved text (a when-note, an edited proposal), and the ?item= it was typed on.
  const [typed, setTyped] = useState<{ id: string | null; item: string | null } | null>(null)
  // Leaving the item for the list gives the text up; the page has asked.
  const typedIn = typed && (url.item !== null || typed.item === null) ? typed : null
  const loadSources = useSourcesLoader()
  const { sources, failed, retry, busy: detailBusy, rereading, leavingId, arrivedIds, markArrived, act, leave } = useTabData({
    slug, reloadKey, item: url.item, load: loadSources, idsOf: (next) => allIds(buildGlossaryRows(next)), onChanged,
  })

  const rows = useMemo(() => (sources ? buildGlossaryRows(sources) : null), [sources])
  const shown = useMemo(() => (rows ? filterGlossaryRows(rows, filter, query) : null), [rows, filter, query])
  // A stale ?item= (a link, or Back after the item was settled) reads as no item; the URL is left alone.
  const linkedRow = rows ? findRow(rows, url.item) ?? findRow(rows, typedIn?.id ?? null) : null
  const fallbackId = shown?.waiting[0]?.id ?? shown?.live[0]?.id ?? null
  const shownRow = useHeldRow(linkedRow, rows ? findRow(rows, fallbackId) : null, rereading || typedIn !== null)
  const shownId = shownRow?.id ?? null
  const reportTyped = (dirty: boolean) => {
    setTyped(dirty ? { id: shownId, item: url.item } : null)
    onDirtyChange(dirty)
  }
  useAssistantFocus({ proposal_id: shownRow?.kind === 'proposal' ? shownRow.proposal.id : undefined })

  /** The row to open once `row` leaves Waiting: the next waiting row, else the one before, else the first live row. */
  function nextAfter(row: GlossaryRow): string | null {
    const waiting = (shown?.waiting ?? []).filter((r) => r.id !== row.id)
    const at = (shown?.waiting ?? []).findIndex((r) => r.id === row.id)
    return (waiting[at] ?? waiting[at - 1] ?? shown?.live[0])?.id ?? null
  }
  const acceptRow = (row: Extract<GlossaryRow, { kind: 'proposal' }>, edit?: ProposalEdit) => {
    const next = nextAfter(row)
    return act(
      'Accepted.',
      () => leave(row.id, () => acceptProposal(slug, row.proposal.id, edit)),
      (out) => {
        const entryId = out.kind === 'glossary' ? out.payload.live?.entry?.id : undefined
        reportTyped(false) // before setItem: the page's guard reads this at once
        if (entryId === undefined) return url.setItem(next)
        markArrived([`e${entryId}`])
        url.setItem(`e${entryId}`)
      },
    )
  }
  const rejectRow = (row: Extract<GlossaryRow, { kind: 'proposal' }>) => {
    const next = nextAfter(row)
    return act('Rejected.', () => leave(row.id, () => rejectProposal(slug, row.proposal.id)), () => {
      reportTyped(false)
      url.setItem(next)
    })
  }
  const restoreRow = (row: Extract<GlossaryRow, { kind: 'proposal' }>) =>
    act('Restored.', () => restoreProposal(slug, row.proposal.id), (back) => url.setItem(`p${back.id}`))
  /** The form or flag is gone after the write, so an ?item= naming it moves to its entry. */
  const toEntry = (item: string, entryId: number) => () => {
    if (url.item !== item) return
    onDirtyChange(false) // before setItem: the page's guard reads this at once
    url.setItem(`e${entryId}`)
    onDirtyChange(typedIn !== null) // another form's when-note may still be typed; the re-read clears this one's
  }
  const keepForm = (form: PendingForm, whenNote: string) =>
    act('Form kept.', () => keepGlossaryForm(slug, form.id, { when_note: whenNote.trim() }), toEntry(`f${form.id}`, form.entry_id))
  const removeForm = (form: GlossaryForm | PendingForm) =>
    act('Form removed.', () => removeGlossaryForm(slug, form.id), 'entry_id' in form ? toEntry(`f${form.id}`, form.entry_id) : undefined)
  const dismissFlag = (flag: EntryFlag) => act('Flag dismissed.', () => removeGlossaryForm(slug, flag.id), toEntry(`x${flag.id}`, flag.entry_id))
  const rollBack = (proposal: GlossaryProposal | AuditProposal) =>
    act('Rolled back.', () => rollbackProposal(slug, proposal.id), (back) => proposal.kind === 'glossary' && url.setItem(`p${back.id}`))

  const editEntry = edit?.id != null ? sources?.entries.find((e) => e.id === edit.id) : undefined
  const editGone = edit?.id != null && !!sources && !editEntry
  const saveEntry = (body: GlossaryBody) =>
    act(
      editEntry ? 'Term saved.' : 'Term added.',
      () => (editEntry ? updateGlossaryEntry(slug, editEntry.id, body) : createGlossaryEntry(slug, body)),
      (saved) => {
        onDirtyChange(false) // before setItem: the page's guard reads this at once
        setEdit(null)
        if (!editEntry) url.setItem(`e${saved.id}`)
      },
    )
  const deleteEntry = (entry: GlossaryOut) => act('Term deleted.', () => deleteGlossaryEntry(slug, entry.id), () => {
    reportTyped(false) // before setItem: the page's guard reads this at once
    url.setItem(null)
  })
  const formsChanged = () => {
    onChanged()
    retry()
  }

  const loadError = failed && (
    <NoticeBox tone="error" action={<button type="button" onClick={retry} className={secondaryButton}>Retry</button>}>
      Could not load the glossary.
    </NoticeBox>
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
            addDisabled={!!edit || detailBusy || typedIn !== null}
          />
        </div>
        <section aria-label="Glossary detail" className={`min-h-0 min-w-0 overflow-y-auto rounded-card border border-rule bg-surface p-5 ${url.item || edit ? '' : 'max-[720px]:hidden'}`}>
          <button type="button" aria-label="Back to list" onClick={() => (edit ? setEdit(null) : url.setItem(null))} className="mb-2 hidden items-center gap-1 text-meta text-indigo max-[720px]:inline-flex">
            <ChevronLeft size={14} aria-hidden="true" />List
          </button>
          {editGone && <NoticeBox tone="error" className="mb-3">This entry was deleted.</NoticeBox>}
          {edit && !editGone ? (
            <EntryEdit
              key={edit.id ?? 'new'}
              slug={slug}
              entry={editEntry ?? null}
              busy={detailBusy}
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
              onKeep={keepForm}
              onRollBackForm={removeForm}
              onRemoveForm={removeForm}
              onDismissFlag={dismissFlag}
              onRollBack={rollBack}
              onEdit={() => setEdit({ id: entryRow.entry.id, item: url.item })}
              onDelete={() => deleteEntry(entryRow.entry)}
              onDirtyChange={reportTyped}
            />
          ) : shownRow?.kind === 'proposal' ? (
            <ProposalView
              key={shownRow.proposal.id}
              slug={slug}
              proposal={shownRow.proposal}
              against={overlappingEntry(sources.entries, shownRow.proposal.key)}
              busy={detailBusy}
              onAccept={(e) => acceptRow(shownRow, e)}
              onReject={() => rejectRow(shownRow)}
              onRestore={() => restoreRow(shownRow)}
              onOpenEntry={(id) => url.setItem(`e${id}`)}
              onDirtyChange={reportTyped}
            />
          ) : null}
        </section>
      </div>
    </div>
  )
}
