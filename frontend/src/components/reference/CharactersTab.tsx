import { ChevronLeft } from 'lucide-react'
import { useEffect, useMemo, useState, type JSX } from 'react'
import { acceptProposal, getCharacters, getGlossary, getProject, getProposals, getSpeakers, rejectProposal, renamePreview, restoreProposal } from '../../services/api'
import type { CharacterProposal, FamilyNameProposal, GlossaryProposal, IdentityProposal, ProposalEdit } from '../../types'
import { NoticeBox } from '../common/NoticeBox'
import { WaitBars } from '../common/WaitBars'
import { secondaryButton } from '../common/buttons'
import { useAssistantFocus } from '../assistant/assistantContext'
import { allCharacterRows, bodyOf, buildCharacterRows, filterCharacterRows, findCharacterRow, trimTag, type CharacterFilter, type CharacterRows, type CharacterSources } from './characterRows'
import { acceptForm, blankForm, tagForm, type Compose } from './characterCompose'
import { CharacterDetail } from './CharacterDetail'
import { CharacterForm } from './CharacterForm'
import { CharactersEmpty } from './CharactersEmpty'
import { CharactersList } from './CharactersList'
import { PersonDetail } from './CharacterNames'
import { FamilyNameDetail } from './FamilyNameDetail'
import { IdentityDetail } from './IdentityDetail'
import { overlappingEntry } from './glossaryRows'
import { ProposalView } from './ProposalView'
import { NewCharacterView } from './NewCharacterView'
import { SpeakerTagView } from './SpeakerTagView'
import { useCharacterWrites } from './useCharacterWrites'
import { useReferenceUrl, type TabProps } from './referenceUrl'
import { useHeldRow, useTabData, useTypedRow } from './useTabData'
import { VndbImportDialog } from './VndbImportDialog'
import { VndbLink } from './VndbLink'

const FILTERS: CharacterFilter[] = ['all', 'waiting', 'unnamed', 'no-lines', 'rejected']
const isFilter = (value: string | null): value is CharacterFilter => FILTERS.some((f) => f === value)

const allIds = (rows: CharacterRows): string[] => allCharacterRows(rows).map((r) => r.id)

async function loadSources(slug: string): Promise<CharacterSources> {
  const [characters, proposals, speakers, entries, glossary, family, identity] = await Promise.all([
    getCharacters(slug), getProposals(slug, 'character'), getSpeakers(slug), getGlossary(slug), getProposals(slug, 'glossary'), getProposals(slug, 'family_name'), getProposals(slug, 'identity'),
  ])
  return {
    characters, proposals: proposals.items.filter((p): p is CharacterProposal => p.kind === 'character'), speakers,
    entries, glossaryProposals: glossary.items.filter((p): p is GlossaryProposal => p.kind === 'glossary'),
    familyProposals: family.items.filter((p): p is FamilyNameProposal => p.kind === 'family_name'),
    identityProposals: identity.items.filter((p): p is IdentityProposal => p.kind === 'identity'),
  }
}

/** The project's VNDB id: read when the tab opens and again after an import, not on every poll tick. `undefined` is not known yet, or the read failed. */
function useVndbId(slug: string): { vndbId: string | null | undefined; reread: () => Promise<void> } {
  const [vndbId, setVndbId] = useState<string | null | undefined>(undefined)
  const reread = () => getProject(slug).then((p) => setVndbId(p.vndb_id), () => undefined)
  useEffect(() => {
    let live = true
    getProject(slug).then((p) => live && setVndbId(p.vndb_id), () => undefined)
    return () => {
      live = false
    }
  }, [slug])
  return { vndbId, reread }
}

/** Counted as the list's Unnamed filter counts them. */
const countUnnamed = async (slug: string): Promise<number> =>
  buildCharacterRows(await loadSources(slug)).waiting.filter((r) => r.kind === 'tag').length

function VndbFooter({ vndbId, disabled, onImport }: { vndbId: string | null | undefined; disabled: boolean; onImport: () => void }): JSX.Element {
  return (
    <>
      {vndbId ? <VndbLink id={vndbId}>VNDB {vndbId}</VndbLink> : vndbId === null && <span>VNDB not linked</span>}
      <button type="button" onClick={onImport} disabled={disabled} className="ml-auto rounded-control border border-rule px-2 py-0.5 text-meta font-medium text-ink hover:bg-paper disabled:opacity-50">
        Import from VNDB
      </button>
    </>
  )
}

export function CharactersTab({ slug, reloadKey, onChanged, onDirtyChange }: TabProps): JSX.Element {
  const url = useReferenceUrl()
  const filter: CharacterFilter = isFilter(url.filter) ? url.filter : 'all'
  const [query, setQuery] = useState('')
  const { typedId, setTypedId } = useTypedRow(url.item) // a style, a name, or an edited proposal
  // The name popup is open: hold the row, so a re-read cannot swap the detail (and the typed text) from under it.
  const [namesOpen, setNamesOpen] = useState(false)
  // `id` is the character being edited; `item` is the ?item= it was opened on, so moving elsewhere closes it.
  const [edit, setEdit] = useState<{ id: number; item: string | null } | null>(null)
  if (edit && edit.item !== url.item) setEdit(null)
  const [compose, setCompose] = useState<Compose | null>(null)
  if (compose && compose.item !== url.item) setCompose(null)
  // Counts the times ?item= went away (browser Back): the name popup then starts over. Gaining one (a late accept) keeps it.
  const [seenItem, setSeenItem] = useState(url.item)
  const [itemDrops, setItemDrops] = useState(0)
  if (seenItem !== url.item) {
    setSeenItem(url.item)
    if (url.item === null) setItemDrops(itemDrops + 1)
  }
  const { sources, isLoading, failed, retry, busy: detailBusy, rereading, leavingId, arrivedIds, act, leave } = useTabData({
    slug, reloadKey, item: url.item, load: loadSources, idsOf: (next) => allIds(buildCharacterRows(next)), onChanged,
  })
  const { vndbId, reread } = useVndbId(slug)
  // Held here, not beside its buttons: the re-read after an import unmounts the empty state.
  const [importOpen, setImportOpen] = useState(false)

  const rows = useMemo(() => (sources ? buildCharacterRows(sources) : null), [sources])
  const shown = useMemo(() => (rows ? filterCharacterRows(rows, filter, query) : null), [rows, filter, query])
  const mostLines = useMemo(() => Math.max(0, ...(sources?.characters.map((c) => c.lines) ?? [])), [sources])
  // A stale ?item= reads as no item; the URL is left alone.
  const linkedRow = rows ? findCharacterRow(rows, url.item, sources?.entries) ?? findCharacterRow(rows, typedId) : null
  // With no characters the empty state opens, not the first waiting row.
  const fallbackId = sources?.characters.length === 0 ? null : (shown?.waiting[0]?.id ?? shown?.game[0]?.id ?? null)
  const shownRow = useHeldRow(linkedRow, rows ? findCharacterRow(rows, fallbackId) : null, rereading || namesOpen || typedId !== null)
  const shownId = shownRow?.id ?? null
  const reportTyped = (dirty: boolean) => {
    setTypedId(dirty ? shownId : null)
    onDirtyChange(dirty)
  }
  useAssistantFocus({ proposal_id: shownRow?.kind === 'proposal' || shownRow?.kind === 'personProposal' || shownRow?.kind === 'familyName' || shownRow?.kind === 'identity' ? shownRow.proposal.id : undefined })

  // The style proposal the detail shows: the row's own, or the open one keyed by a character's name.
  const character = shownRow?.kind === 'character' || shownRow?.kind === 'proposal' ? shownRow.character : null
  const style = shownRow?.kind === 'proposal' && !shownRow.proposal.payload.is_new
    ? shownRow.proposal
    : shownRow?.kind === 'character'
      ? (sources?.proposals.find((p) => !p.payload.is_new && (p.status === 'pending' || p.status === 'flagged') && p.key === shownRow.character.name_jp) ?? null)
      : null

  /** The row to open once the style row leaves Waiting: the next waiting row, else the one before, else the first game row. */
  function nextAfter(rowId: string): string | null {
    const waiting = (shown?.waiting ?? []).filter((r) => r.id !== rowId)
    const at = (shown?.waiting ?? []).findIndex((r) => r.id === rowId)
    return (waiting[at] ?? waiting[at - 1] ?? shown?.game[0])?.id ?? null
  }
  const { acceptStyle, rejectStyle, restoreStyle, saveCharacter, acceptNew, acceptWithForm, addBlank, addFromTag, addTag, removeCharacter } = useCharacterWrites({
    slug, act, leave, retry, onChanged, onDirtyChange: reportTyped, setItem: url.setItem, edit, setEdit, setCompose, shownRow, character, nextAfter,
  })
  const editing = edit ? sources?.characters.find((c) => c.id === edit.id) : undefined
  const rereadTab = () => { onChanged(); retry() }

  // A person proposal is a glossary proposal: Accept lands on its new row, which resolves to the character it belongs to.
  const acceptPerson = (proposal: GlossaryProposal, change?: ProposalEdit) => {
    const rowId = `g${proposal.id}`
    const next = nextAfter(rowId)
    return act('Accepted.', () => leave(rowId, () => acceptProposal(slug, proposal.id, change)), (out) => {
      const entryId = out.kind === 'glossary' ? out.payload.live?.entry?.id : undefined
      reportTyped(false) // before setItem: the page's guard reads this at once
      url.setItem(entryId === undefined ? next : `e${entryId}`)
    })
  }
  const rejectPerson = (proposal: GlossaryProposal) => {
    const rowId = `g${proposal.id}`
    const next = nextAfter(rowId)
    return act('Rejected.', () => leave(rowId, () => rejectProposal(slug, proposal.id)), () => {
      reportTyped(false)
      url.setItem(next)
    })
  }
  // Accept renames the character, so the tab lands on it; a refused accept (409) keeps the detail and shows the server's text.
  const acceptFamily = (proposal: FamilyNameProposal, change: ProposalEdit) => {
    const rowId = `n${proposal.id}`
    const next = nextAfter(rowId)
    return act('Accepted.', () => leave(rowId, () => acceptProposal(slug, proposal.id, change)), (out) => {
      reportTyped(false)
      url.setItem(out.kind === 'family_name' ? `c${out.payload.character_id}` : next)
    })
  }
  const rejectFamily = (proposal: FamilyNameProposal) => {
    const rowId = `n${proposal.id}`
    const next = nextAfter(rowId)
    return act('Rejected.', () => leave(rowId, () => rejectProposal(slug, proposal.id)), () => {
      reportTyped(false)
      url.setItem(next)
    })
  }
  const restoreFamily = (proposal: FamilyNameProposal) => act('Restored.', () => restoreProposal(slug, proposal.id), (back) => url.setItem(`n${back.id}`))
  // Accept adds the notes to both characters; the tab lands on the first.
  const acceptIdentity = (proposal: IdentityProposal, change: ProposalEdit) => {
    const rowId = `i${proposal.id}`
    const next = nextAfter(rowId)
    return act('Accepted.', () => leave(rowId, () => acceptProposal(slug, proposal.id, change)), (out) => {
      reportTyped(false)
      url.setItem(out.kind === 'identity' ? `c${out.payload.character_ids[0]}` : next)
    })
  }
  const rejectIdentity = (proposal: IdentityProposal) => {
    const rowId = `i${proposal.id}`
    const next = nextAfter(rowId)
    return act('Rejected.', () => leave(rowId, () => rejectProposal(slug, proposal.id)), () => {
      reportTyped(false)
      url.setItem(next)
    })
  }
  const restoreIdentity = (proposal: IdentityProposal) => act('Restored.', () => restoreProposal(slug, proposal.id), (back) => url.setItem(`i${back.id}`))
  const restorePerson = (proposal: GlossaryProposal) => act('Restored.', () => restoreProposal(slug, proposal.id), (back) => url.setItem(`g${back.id}`))
  /** An entry another tab owns opens there; a person row opens here, under its character. */
  const openEntry = (id: number) => {
    if (sources?.entries.find((e) => e.id === id)?.category !== 'person') url.setTab('glossary')
    url.setItem(`e${id}`)
  }
  /** Linked by Belongs to: the row now sits under that character. Run through `act` so the detail holds until the re-read. */
  const linked = (characterId: number) => act(null, async () => characterId, (id) => {
    reportTyped(false)
    url.setItem(`c${id}`)
  })

  const loadError = failed && (
    <NoticeBox tone="error" action={<button type="button" onClick={retry} className={secondaryButton}>Retry</button>}>
      Could not load the characters.
    </NoticeBox>
  )
  const characters = sources?.characters ?? []
  const entries = sources?.entries ?? []
  const showEmpty = sources?.characters.length === 0 && !shownRow
  const formOpen = compose !== null || edit !== null
  /** Back from a form closes it (its draft goes with it); otherwise it leaves the item. */
  const back = () => {
    if (!formOpen) return url.setItem(null)
    onDirtyChange(false)
    setCompose(null)
    setEdit(null)
  }

  return (
    <div aria-busy={isLoading} className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      <div className="grid min-h-0 flex-1 grid-cols-[288px_minmax(0,1fr)] gap-4 xl:grid-cols-[360px_minmax(0,1fr)] max-[720px]:grid-cols-1">
        <div className={`flex min-h-0 flex-col gap-2 ${url.item || formOpen ? 'max-[720px]:hidden' : ''}`}>
          <CharactersList
            rows={shown}
            isLoading={isLoading}
            hasCharacters={characters.length > 0}
            mostLines={mostLines}
            selectedId={shownRow?.id ?? null}
            leavingId={leavingId}
            arrivedIds={arrivedIds}
            query={query}
            onQuery={setQuery}
            filter={filter}
            onFilter={(f) => url.setFilter(f)}
            onSelect={(id, opts) => url.setItem(id, opts)}
            onAddCharacter={() => setCompose({ mode: 'blank', item: url.item })}
            addDisabled={formOpen || typedId !== null || detailBusy}
            footer={<VndbFooter vndbId={vndbId} disabled={!sources || formOpen || typedId !== null} onImport={() => setImportOpen(true)} />}
          />
        </div>
        <section aria-label="Characters detail" className={`min-h-0 min-w-0 overflow-y-auto rounded-card border border-rule bg-surface p-5 ${url.item || showEmpty || formOpen ? '' : 'max-[720px]:hidden'}`}>
          {(url.item || formOpen) && (
            <button type="button" aria-label="Back to list" onClick={back} className="mb-2 hidden items-center gap-1 text-meta text-indigo max-[720px]:inline-flex">
              <ChevronLeft size={14} aria-hidden="true" />List
            </button>
          )}
          {edit && !editing ? (
            <NoticeBox tone="error" action={<button type="button" onClick={() => { onDirtyChange(false); setEdit(null) }} className={secondaryButton}>Cancel</button>}>
              This character was deleted.
            </NoticeBox>
          ) : edit && editing ? (
            <CharacterForm
              key={`e${editing.id}`}
              mode="edit"
              initial={bodyOf(editing)}
              busy={detailBusy}
              onSave={saveCharacter}
              rowUpdates={(family_en, given_en) => renamePreview(slug, editing.id, { family_en, given_en })}
              onCancel={() => setEdit(null)}
              onDirtyChange={onDirtyChange}
            />
          ) : compose ? (
            <CharacterForm
              key={compose.mode === 'accept' ? `p${compose.proposal.id}` : compose.mode === 'new' ? `t${compose.tag}` : 'blank'}
              mode={compose.mode === 'accept' ? 'accept' : 'new'}
              initial={compose.mode === 'accept' ? acceptForm(compose.proposal) : compose.mode === 'new' ? tagForm(compose.tag) : blankForm}
              tagOf={compose.mode === 'new' ? { tag: compose.tag, characters, onAddTag: (id) => { const target = characters.find((c) => c.id === id); if (target) void addTag(compose.rowId, compose.tag, target) } } : undefined}
              busy={detailBusy}
              onSave={(body) => compose.mode === 'accept' ? acceptWithForm(compose, body) : compose.mode === 'new' ? addFromTag(compose.rowId, body) : addBlank(body)}
              onCancel={() => setCompose(null)}
              onDirtyChange={onDirtyChange}
            />
          ) : shownRow?.kind === 'proposal' && shownRow.proposal.payload.is_new ? (
            <NewCharacterView
              key={shownRow.id}
              slug={slug}
              proposal={shownRow.proposal}
              busy={detailBusy}
              onAccept={() => void acceptNew(shownRow.proposal)}
              onEditThenAccept={() => setCompose({ mode: 'accept', item: url.item, proposal: shownRow.proposal, sent: false, accepted: null })}
              onReject={() => void rejectStyle(shownRow.proposal)}
              onRestore={() => void restoreStyle(shownRow.proposal)}
            />
          ) : shownRow?.kind === 'personProposal' ? (
            <ProposalView
              key={shownRow.proposal.id}
              slug={slug}
              proposal={shownRow.proposal}
              against={overlappingEntry(entries, shownRow.proposal.key)}
              busy={detailBusy}
              onAccept={(change) => void acceptPerson(shownRow.proposal, change)}
              onReject={() => void rejectPerson(shownRow.proposal)}
              onRestore={() => void restorePerson(shownRow.proposal)}
              onOpenEntry={openEntry}
              onDirtyChange={reportTyped}
            />
          ) : shownRow?.kind === 'familyName' ? (
            <FamilyNameDetail
              key={shownRow.proposal.id}
              slug={slug}
              proposal={shownRow.proposal}
              character={characters.find((c) => c.id === shownRow.proposal.payload.character_id) ?? null}
              busy={detailBusy}
              onAccept={(change) => void acceptFamily(shownRow.proposal, change)}
              onReject={() => void rejectFamily(shownRow.proposal)}
              onRestore={() => void restoreFamily(shownRow.proposal)}
              onDirtyChange={reportTyped}
            />
          ) : shownRow?.kind === 'identity' ? (
            <IdentityDetail
              key={shownRow.proposal.id}
              slug={slug}
              proposal={shownRow.proposal}
              characters={[
                characters.find((c) => c.id === shownRow.proposal.payload.character_ids[0]) ?? null,
                characters.find((c) => c.id === shownRow.proposal.payload.character_ids[1]) ?? null,
              ]}
              busy={detailBusy}
              onAccept={(change) => void acceptIdentity(shownRow.proposal, change)}
              onReject={() => void rejectIdentity(shownRow.proposal)}
              onRestore={() => void restoreIdentity(shownRow.proposal)}
              onDirtyChange={reportTyped}
            />
          ) : shownRow?.kind === 'person' ? (
            <PersonDetail
              key={shownRow.id}
              slug={slug}
              entry={shownRow.entry}
              characters={characters}
              busy={detailBusy}
              run={act}
              onLinked={(id) => void linked(id)}
              onDeleted={() => { reportTyped(false); url.setItem(null) }}
              onFormsChanged={rereadTab}
              onDirtyChange={reportTyped}
            />
          ) : shownRow?.kind === 'tag' ? (
            <SpeakerTagView
              key={shownRow.id}
              slug={slug}
              tag={trimTag(shownRow.tag)}
              lines={shownRow.lines}
              busy={detailBusy}
              onEdit={() => setCompose({ mode: 'new', item: url.item, tag: trimTag(shownRow.tag), rowId: shownRow.id })}
            />
          ) : (character || style) ? (
            <CharacterDetail
              slug={slug}
              character={character}
              style={style}
              focusStyle={shownRow?.kind === 'proposal'}
              itemDrops={itemDrops}
              busy={detailBusy}
              onAcceptStyle={(text) => style && acceptStyle(style, text)}
              onRejectStyle={(namesTyped) => style && rejectStyle(style, namesTyped)}
              onRestoreStyle={() => style && restoreStyle(style)}
              onEdit={() => character && setEdit({ id: character.id, item: url.item })}
              onDelete={() => character && removeCharacter(character)}
              onDirtyChange={reportTyped}
              entries={entries}
              characters={characters}
              onNamesChanged={rereadTab}
              onNamesDialogChange={setNamesOpen}
            />
          ) : showEmpty ? (
            <CharactersEmpty onImport={() => setImportOpen(true)} onAddCharacter={() => setCompose({ mode: 'blank', item: url.item })} />
          ) : isLoading && <WaitBars rows={5} />}
        </section>
      </div>
      {importOpen && (
        <VndbImportDialog
          slug={slug}
          vndbId={vndbId ?? null}
          countUnnamed={() => countUnnamed(slug)}
          onImported={() => { rereadTab(); void reread() }}
          onClose={() => setImportOpen(false)}
        />
      )}
    </div>
  )
}
