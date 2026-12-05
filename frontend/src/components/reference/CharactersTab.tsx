import { ChevronLeft } from 'lucide-react'
import { useEffect, useMemo, useState, type JSX } from 'react'
import { acceptProposal, createCharacter, deleteCharacter, getCharacters, getProject, getProposals, getSpeakers, importVndb, rejectProposal, restoreProposal, updateCharacter } from '../../services/api'
import type { CharacterBody, CharacterOut, CharacterProposal } from '../../types'
import { secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { useAssistantFocus } from '../assistant/assistantContext'
import { importSummary } from '../settings/vndbSummary'
import { bodyOf, buildCharacterRows, filterCharacterRows, findCharacterRow, joinName, trimTag, type CharacterFilter, type CharacterRows, type CharacterSources } from './characterRows'
import { CharacterDetail } from './CharacterDetail'
import { CharacterForm } from './CharacterForm'
import { CharactersList } from './CharactersList'
import { NewCharacterView } from './NewCharacterView'
import { SpeakerTagView } from './SpeakerTagView'
import { useReferenceUrl, type TabProps } from './referenceUrl'
import { useHeldRow, useTabData } from './useTabData'

const FILTERS: CharacterFilter[] = ['all', 'waiting', 'unnamed', 'no-lines', 'rejected']
const isFilter = (value: string | null): value is CharacterFilter => FILTERS.some((f) => f === value)

/** The form open on a proposed new character (Edit, then accept) or an unnamed tag (a new character from it). `item` is the ?item= it opened on. */
type Compose =
  | { mode: 'accept'; item: string | null; proposal: CharacterProposal; accepted: number | null } // accepted: the character the accept made, once it did
  | { mode: 'new'; item: string | null; tag: string; rowId: string } // rowId: the tag row's own id, which `leave` needs

const acceptForm = (p: CharacterProposal): CharacterBody => ({
  name_jp: trimTag(p.key), family_en: '', given_en: p.payload.name, speaker_en: '', aliases: [trimTag(p.key)], gender: '', notes: '', personality_prompt: p.payload.style,
})
const tagForm = (tag: string): CharacterBody => ({
  name_jp: tag, family_en: '', given_en: '', speaker_en: '', aliases: [tag], gender: '', notes: '', personality_prompt: '',
})

const allIds = (rows: CharacterRows): string[] => [...rows.waiting, ...rows.game, ...rows.noLines, ...rows.rejected].map((r) => r.id)

async function loadSources(slug: string): Promise<CharacterSources> {
  const [characters, proposals, speakers] = await Promise.all([getCharacters(slug), getProposals(slug, 'character'), getSpeakers(slug)])
  return { characters, proposals: proposals.items.filter((p): p is CharacterProposal => p.kind === 'character'), speakers }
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

function VndbFooter({ slug, vndbId, reread, onImported }: { slug: string; vndbId: string | null | undefined; reread: () => Promise<void>; onImported: () => void }): JSX.Element {
  const [importing, setImporting] = useState(false)
  const [message, setMessage] = useState<{ tone: 'status' | 'alert'; text: string } | null>(null)
  async function run() {
    setImporting(true)
    setMessage(null)
    try {
      const result = await importVndb(slug)
      setMessage({ tone: 'status', text: importSummary(result) })
      onImported()
      await reread()
    } catch (err) {
      setMessage({ tone: 'alert', text: detailMessage(err, 'Could not import from VNDB.') })
    } finally {
      setImporting(false)
    }
  }
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {vndbId !== undefined && <span>{vndbId ? `VNDB ${vndbId}` : 'VNDB not linked'}</span>}
        {vndbId && (
          <button type="button" disabled={importing} onClick={() => void run()} className="rounded-control border border-rule px-2 py-0.5 text-meta font-medium text-ink hover:bg-paper disabled:opacity-50">
            Import names again
          </button>
        )}
      </div>
      {message && (
        <p role={message.tone} className={message.tone === 'alert' ? 'text-crimson' : 'text-ink'}>{message.text}</p>
      )}
    </div>
  )
}

export function CharactersTab({ slug, reloadKey, onChanged, onDirtyChange }: TabProps): JSX.Element {
  const url = useReferenceUrl()
  const filter: CharacterFilter = isFilter(url.filter) ? url.filter : 'all'
  const [query, setQuery] = useState('')
  // `id` is the character being edited; `item` is the ?item= it was opened on, so moving elsewhere closes it.
  const [edit, setEdit] = useState<{ id: number; item: string | null } | null>(null)
  if (edit && edit.item !== url.item) setEdit(null)
  const [compose, setCompose] = useState<Compose | null>(null)
  if (compose && compose.item !== url.item) setCompose(null)
  const { sources, failed, retry, busy: detailBusy, rereading, error: detailError, leavingId, arrivedIds, act, leave } = useTabData({
    slug, reloadKey, item: url.item, load: loadSources, idsOf: (next) => allIds(buildCharacterRows(next)), onChanged,
  })
  const { vndbId, reread } = useVndbId(slug)

  const rows = useMemo(() => (sources ? buildCharacterRows(sources) : null), [sources])
  const shown = useMemo(() => (rows ? filterCharacterRows(rows, filter, query) : null), [rows, filter, query])
  const mostLines = useMemo(() => Math.max(0, ...(sources?.characters.map((c) => c.lines) ?? [])), [sources])
  // A stale ?item= reads as no item; the URL is left alone.
  const linkedRow = rows ? findCharacterRow(rows, url.item) : null
  const fallbackId = shown?.waiting[0]?.id ?? shown?.game[0]?.id ?? null
  const shownRow = useHeldRow(linkedRow, rows ? findCharacterRow(rows, fallbackId) : null, rereading)
  useAssistantFocus({ proposal_id: shownRow?.kind === 'proposal' ? shownRow.proposal.id : undefined })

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
  const acceptStyle = (proposal: CharacterProposal, text?: string) => {
    const rowId = `p${proposal.id}`
    const next = character ? `c${character.id}` : nextAfter(rowId)
    return act(() => leave(rowId, () => acceptProposal(slug, proposal.id, text === undefined ? undefined : { style: text })), () => {
      onDirtyChange(false) // before setItem: the page's guard reads this at once
      url.setItem(next)
    })
  }
  const rejectStyle = (proposal: CharacterProposal) => {
    const rowId = `p${proposal.id}`
    // From a character's own row, stay on the character (as Accept does); from a proposal row, go to the next waiting row.
    const next = shownRow?.kind === 'character' ? shownRow.id : nextAfter(rowId)
    return act(() => leave(rowId, () => rejectProposal(slug, proposal.id)), () => {
      onDirtyChange(false)
      url.setItem(next)
    })
  }
  const restoreStyle = (proposal: CharacterProposal) =>
    act(() => restoreProposal(slug, proposal.id), (back) => url.setItem(`p${back.id}`))
  const editing = edit ? sources?.characters.find((c) => c.id === edit.id) : undefined
  const saveCharacter = (body: CharacterBody) =>
    act(() => updateCharacter(slug, edit!.id, body), () => {
      onDirtyChange(false)
      setEdit(null)
    })
  const acceptNew = (proposal: CharacterProposal) => {
    const rowId = `p${proposal.id}`
    return act(() => leave(rowId, () => acceptProposal(slug, proposal.id)), () => {
      onDirtyChange(false)
      url.setItem(`t${trimTag(proposal.key)}`)
    })
  }
  /** Accept reads only name and style, so the rest of the form goes to the character it made. A refused PATCH leaves it as the accept made it. */
  const acceptWithForm = (form: Extract<Compose, { mode: 'accept' }>, body: CharacterBody) =>
    act(async () => {
      let id = form.accepted
      if (id === null) {
        await acceptProposal(slug, form.proposal.id, { name: joinName(body.family_en, body.given_en), style: body.personality_prompt })
        const key = trimTag(form.proposal.key)
        id = (await getCharacters(slug)).find((c) => trimTag(c.name_jp) === key)?.id ?? null
        if (id === null) throw new Error('Accepted, but the new character could not be found to save the rest.')
        setCompose({ ...form, accepted: id })
      }
      try {
        return await updateCharacter(slug, id, body)
      } catch (err) {
        onChanged() // the accept went through: the tab re-reads even though the form stays
        retry()
        throw err
      }
    }, () => {
      onDirtyChange(false)
      setCompose(null) // the URL may not change (opened on t<key>, name kept)
      url.setItem(`t${body.name_jp}`)
    })
  const addFromTag = (rowId: string, body: CharacterBody) =>
    act(() => leave(rowId, () => createCharacter(slug, body)), (made) => {
      onDirtyChange(false)
      setCompose(null)
      url.setItem(`c${made.id}`)
    })
  const addTag = (rowId: string, tag: string, target: CharacterOut) =>
    act(() => leave(rowId, () => updateCharacter(slug, target.id, { aliases: target.aliases.some((a) => trimTag(a) === tag) ? target.aliases : [...target.aliases, tag] })), () => {
      onDirtyChange(false)
      setCompose(null)
      url.setItem(`c${target.id}`)
    })
  const removeCharacter = (target: { id: number }) => act(() => deleteCharacter(slug, target.id), () => url.setItem(null))

  const loadError = failed && (
    <div role="alert" className="flex items-center gap-3 text-body text-crimson">
      Could not load the characters.
      <button type="button" onClick={retry} className="rounded-control border border-rule px-2.5 py-1 text-meta text-ink">Retry</button>
    </div>
  )
  if (!shown || !sources) return loadError || <p className="text-body text-muted">Loading…</p>

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      <div className="grid min-h-0 flex-1 grid-cols-[288px_minmax(0,1fr)] gap-4 xl:grid-cols-[360px_minmax(0,1fr)] max-[720px]:grid-cols-1">
        <div className={`flex min-h-0 flex-col ${url.item ? 'max-[720px]:hidden' : ''}`}>
          <CharactersList
            rows={shown}
            hasCharacters={sources.characters.length > 0}
            mostLines={mostLines}
            selectedId={shownRow?.id ?? null}
            leavingId={leavingId}
            arrivedIds={arrivedIds}
            query={query}
            onQuery={setQuery}
            filter={filter}
            onFilter={(f) => url.setFilter(f)}
            onSelect={(id, opts) => url.setItem(id, opts)}
            onAddCharacter={() => undefined}
            addDisabled={false}
            footer={<VndbFooter slug={slug} vndbId={vndbId} reread={reread} onImported={() => { onChanged(); retry() }} />}
          />
        </div>
        <section aria-label="Characters detail" className={`min-w-0 rounded-card border border-rule bg-surface p-5 ${url.item ? '' : 'max-[720px]:hidden'}`}>
          <button type="button" aria-label="Back to list" onClick={() => url.setItem(null)} className="mb-2 hidden items-center gap-1 text-meta text-indigo max-[720px]:inline-flex">
            <ChevronLeft size={14} aria-hidden="true" />List
          </button>
          {edit && !editing ? (
            <div className="flex items-center gap-3">
              <p role="alert" className="text-body text-crimson">This character was deleted.</p>
              <button type="button" onClick={() => { onDirtyChange(false); setEdit(null) }} className={secondaryButton}>Cancel</button>
            </div>
          ) : edit && editing ? (
            <CharacterForm
              key={`e${editing.id}`}
              mode="edit"
              initial={bodyOf(editing)}
              busy={detailBusy}
              error={detailError}
              onSave={saveCharacter}
              onCancel={() => setEdit(null)}
              onDirtyChange={onDirtyChange}
            />
          ) : compose ? (
            <CharacterForm
              key={compose.mode === 'accept' ? `p${compose.proposal.id}` : `t${compose.tag}`}
              mode={compose.mode}
              initial={compose.mode === 'accept' ? acceptForm(compose.proposal) : tagForm(compose.tag)}
              tagOf={compose.mode === 'new' ? { tag: compose.tag, characters: sources.characters, onAddTag: (id) => { const target = sources.characters.find((c) => c.id === id); if (target) void addTag(compose.rowId, compose.tag, target) } } : undefined}
              busy={detailBusy}
              error={detailError}
              onSave={(body) => compose.mode === 'accept' ? acceptWithForm(compose, body) : addFromTag(compose.rowId, body)}
              onCancel={() => setCompose(null)}
              onDirtyChange={onDirtyChange}
            />
          ) : shownRow?.kind === 'proposal' && shownRow.proposal.payload.is_new ? (
            <NewCharacterView
              key={shownRow.id}
              slug={slug}
              proposal={shownRow.proposal}
              busy={detailBusy}
              error={detailError}
              onAccept={() => void acceptNew(shownRow.proposal)}
              onEditThenAccept={() => setCompose({ mode: 'accept', item: url.item, proposal: shownRow.proposal, accepted: null })}
              onReject={() => void rejectStyle(shownRow.proposal)}
              onRestore={() => void restoreStyle(shownRow.proposal)}
            />
          ) : shownRow?.kind === 'tag' ? (
            <SpeakerTagView
              key={shownRow.id}
              slug={slug}
              tag={trimTag(shownRow.tag)}
              lines={shownRow.lines}
              error={detailError}
              busy={detailBusy}
              onEdit={() => setCompose({ mode: 'new', item: url.item, tag: trimTag(shownRow.tag), rowId: shownRow.id })}
            />
          ) : (character || style) ? (
            <CharacterDetail
              slug={slug}
              character={character}
              style={style}
              focusStyle={shownRow?.kind === 'proposal'}
              busy={detailBusy}
              error={detailError}
              onAcceptStyle={(text) => style && acceptStyle(style, text)}
              onRejectStyle={() => style && rejectStyle(style)}
              onRestoreStyle={() => style && restoreStyle(style)}
              onEdit={() => character && setEdit({ id: character.id, item: url.item })}
              onDelete={() => character && removeCharacter(character)}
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
