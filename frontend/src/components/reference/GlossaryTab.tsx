import { ChevronLeft } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type JSX } from 'react'
import type { GlossaryProposal } from '../../types'
import { getAudit, getEntryFlags, getGlossary, getPendingForms, getProposals } from '../../services/api'
import { useAssistantFocus } from '../assistant/assistantContext'
import { GlossaryList } from './GlossaryList'
import { JaName } from './JaName'
import {
  buildGlossaryRows, filterGlossaryRows, findRow, type GlossaryFilter, type GlossaryRows, type GlossarySources,
} from './glossaryRows'
import { useReferenceUrl, type TabProps } from './referenceUrl'

const ARRIVED_MS = 1400
const FILTERS: GlossaryFilter[] = ['all', 'waiting', 'flexible', 'edited', 'rejected']
const isFilter = (value: string | null): value is GlossaryFilter => FILTERS.some((f) => f === value)

const allIds = (rows: GlossaryRows): string[] => [...rows.waiting, ...rows.live, ...rows.rejected].map((r) => r.id)

async function loadSources(slug: string): Promise<GlossarySources> {
  const [entries, proposals, forms, flags, audit] = await Promise.all([
    getGlossary(slug), getProposals(slug, 'glossary'), getPendingForms(slug), getEntryFlags(slug), getAudit(slug),
  ])
  return { entries, proposals: proposals.items.filter((p): p is GlossaryProposal => p.kind === 'glossary'), forms, flags, audit: audit.items }
}

export function GlossaryTab({ slug, reloadKey }: TabProps): JSX.Element {
  const url = useReferenceUrl()
  const filter: GlossaryFilter = isFilter(url.filter) ? url.filter : 'all'
  const [sources, setSources] = useState<GlossarySources | null>(null)
  const [failed, setFailed] = useState(false)
  const [retryKey, setRetryKey] = useState(0)
  const [query, setQuery] = useState('')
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
  const shownId = url.item ?? shown?.waiting[0]?.id ?? shown?.live[0]?.id ?? null
  const shownRow = rows ? findRow(rows, shownId) : null
  useAssistantFocus({ proposal_id: shownRow?.kind === 'proposal' ? shownRow.proposal.id : undefined })

  const loadError = failed && (
    <div role="alert" className="flex items-center gap-3 text-body text-crimson">
      Could not load the glossary.
      <button type="button" onClick={() => setRetryKey((k) => k + 1)} className="rounded-control border border-rule px-2.5 py-1 text-meta text-ink">Retry</button>
    </div>
  )
  if (!shown) return loadError || <p className="text-body text-muted">Loading…</p>

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      <div className="grid min-h-0 flex-1 grid-cols-[288px_minmax(0,1fr)] gap-4 xl:grid-cols-[360px_minmax(0,1fr)] max-[720px]:grid-cols-1">
        <div className={`flex min-h-0 flex-col ${url.item ? 'max-[720px]:hidden' : ''}`}>
          <GlossaryList
            rows={shown}
            liveTotal={shown.live.length}
            selectedId={shownId}
            leavingId={null} // Task 8 sets it when an accept moves a row out of Waiting
            arrivedIds={arrivedIds}
            query={query}
            onQuery={setQuery}
            filter={filter}
            onFilter={(f) => url.setFilter(f)}
            onSelect={(id, opts) => url.setItem(id, opts)}
            onAddTerm={() => {}} // Task 7 opens the edit form
          />
        </div>
        <section aria-label="Glossary detail" className={`min-w-0 rounded-card border border-rule bg-surface p-5 ${url.item ? '' : 'max-[720px]:hidden'}`}>
          <button type="button" aria-label="Back to list" onClick={() => url.setItem(null)} className="mb-2 hidden items-center gap-1 text-meta text-indigo max-[720px]:inline-flex">
            <ChevronLeft size={14} aria-hidden="true" />List
          </button>
          {shownRow && <h2 className="font-semibold text-ink"><JaName text={shownRow.japanese} /></h2>}
        </section>
      </div>
    </div>
  )
}
