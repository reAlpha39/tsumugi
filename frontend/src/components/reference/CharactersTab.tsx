import { ChevronLeft } from 'lucide-react'
import { useEffect, useMemo, useState, type JSX } from 'react'
import { getCharacters, getProject, getProposals, getSpeakers, importVndb } from '../../services/api'
import type { CharacterProposal } from '../../types'
import { detailMessage } from '../common/errors'
import { useAssistantFocus } from '../assistant/assistantContext'
import { importSummary } from '../settings/vndbSummary'
import { buildCharacterRows, filterCharacterRows, findCharacterRow, type CharacterFilter, type CharacterRows, type CharacterSources } from './characterRows'
import { CharactersList } from './CharactersList'
import { useReferenceUrl, type TabProps } from './referenceUrl'
import { useHeldRow, useTabData } from './useTabData'

const FILTERS: CharacterFilter[] = ['all', 'waiting', 'unnamed', 'no-lines', 'rejected']
const isFilter = (value: string | null): value is CharacterFilter => FILTERS.some((f) => f === value)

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

export function CharactersTab({ slug, reloadKey, onChanged }: TabProps): JSX.Element {
  const url = useReferenceUrl()
  const filter: CharacterFilter = isFilter(url.filter) ? url.filter : 'all'
  const [query, setQuery] = useState('')
  const { sources, failed, retry, rereading, leavingId, arrivedIds } = useTabData({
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
        </section>
      </div>
    </div>
  )
}
