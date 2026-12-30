import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useAssistantChanges, useAssistantFocus } from '../components/assistant/assistantContext'
import { Card } from '../components/common/Card'
import { EmptyState } from '../components/common/EmptyState'
import type { Chip } from '../components/common/FilterChips'
import { LeaveGuard } from '../components/common/LeaveGuard'
import { ListDetail } from '../components/common/ListDetail'
import { PageWait } from '../components/common/PageWait'
import { secondaryButton } from '../components/common/buttons'
import { SELECT } from '../components/common/controls'
import { dialogOpen } from '../components/common/dialogOpen'
import { isTyping } from '../components/common/isTyping'
import { NeedsDetail } from '../components/needs/NeedsDetail'
import { NeedsList } from '../components/needs/NeedsList'
import { QcRecheck } from '../components/needs/QcRecheck'
import { RUN_POLL_MS, useShellRefresh } from '../context'
import { getLines, getNeedsCounts, getProject } from '../services/api'
import type { LineOut, NeedsCounts, ProjectOut } from '../types'

const GLOSSARY = 'glossary'

// The list and the selection live in one value, so every update (a load, a key, a finished action) is one
// functional step on the latest state and overlapping actions cannot overwrite each other.
interface Queue {
  items: LineOut[]
  total: number
  selected: number | null
}

function loaded(prev: Queue | null, items: LineOut[], total: number): Queue {
  const previous = prev?.selected ?? null
  const kept = items.some((item) => item.id === previous)
  return { items, total, selected: kept ? previous : (items[0]?.id ?? null) }
}

function moved(queue: Queue | null, step: number): Queue | null {
  if (!queue) return queue
  const next = queue.items[queue.items.findIndex((item) => item.id === queue.selected) + step]
  return next ? { ...queue, selected: next.id } : queue
}

function without(queue: Queue | null, lineId: number): Queue | null {
  const at = queue?.items.findIndex((item) => item.id === lineId) ?? -1
  if (!queue || at < 0) return queue
  const items = queue.items.filter((item) => item.id !== lineId)
  // The next line takes the place, or the previous one at the end; a selection the person moved is kept.
  const selected = queue.selected === lineId ? (items[Math.min(at, items.length - 1)]?.id ?? null) : queue.selected
  return { items, total: Math.max(0, queue.total - 1), selected }
}

/** The queue of lines the agents left for the person, and the one selected, side by side. */
export function NeedsYouPage({ slug }: { slug: string }) {
  const refreshRail = useShellRefresh()
  // The filter stands in the address, so Back from a glossary entry returns to it.
  const [params, setParams] = useSearchParams()
  const picked = params.get('reason') ?? 'all'
  const term = (picked === GLOSSARY && params.get('term')) || ''
  const filterBy = (reason: string, byTerm = '') =>
    setParams({ ...(reason !== 'all' && { reason }), ...(byTerm && { term: byTerm }) }, { replace: true })
  const [queue, setQueue] = useState<Queue | null>(null)
  const [reading, setReading] = useState(false) // on a phone: the picked line shows, not the queue
  const [failed, setFailed] = useState(false)
  const [reads, setReads] = useState(0)
  const [accepted, setAccepted] = useState<number | null>(null)
  const [counts, setCounts] = useState<NeedsCounts | null>(null)
  const [countsFailed, setCountsFailed] = useState(false)
  const [countReads, setCountReads] = useState(0)
  const [drafts, setDrafts] = useState<Record<number, string>>({})
  const [project, setProject] = useState<ProjectOut | null>(null)
  const [projectReads, setProjectReads] = useState(0)

  useAssistantFocus({ line_id: queue?.selected ?? undefined })
  useAssistantChanges(() => {
    setReads((n) => n + 1)
    setCountReads((n) => n + 1)
    setProjectReads((n) => n + 1)
  })

  const empty = picked === 'all' && queue?.total === 0
  const needsMore = queue !== null && queue.items.length === 0 && queue.total > 0 // the queue held more than one window

  useEffect(() => {
    let current = true
    getLines(slug, { needs_you: true, ...(picked !== 'all' && { reason: picked }), ...(term && { term }) }).then(
      (page) => {
        if (!current) return
        setQueue((prev) => loaded(prev, page.items, page.total))
        setFailed(false)
      },
      () => current && setFailed(true),
    )
    return () => {
      current = false
    }
  }, [slug, reads, picked, term])

  useEffect(() => {
    let current = true
    getNeedsCounts(slug).then(
      (data) => {
        if (!current) return
        setCounts(data)
        setCountsFailed(false)
      },
      () => {
        if (!current) return
        setCountsFailed(true)
      },
    )
    return () => {
      current = false
    }
  }, [slug, countReads])

  // A group or a term with no line left gives way to the wider list, for good: the address drops it.
  const groupGone = counts !== null && picked !== 'all' && !counts.groups.some((g) => g.key === picked && g.count > 0)
  const termGone = counts !== null && term !== '' && !counts.terms.some((t) => t.term === term)
  useEffect(() => {
    if (groupGone) setParams({}, { replace: true })
    else if (termGone) setParams({ reason: GLOSSARY }, { replace: true })
  }, [groupGone, termGone, setParams])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- reads the next window when the loaded one is used up
    if (needsMore) setReads((n) => n + 1)
  }, [needsMore])

  useEffect(() => {
    let current = true
    getProject(slug).then(
      (data) => {
        if (!current) return
        setProject(data)
        setAccepted(data.progress.accepted)
      },
      // The page works without the project read; the Re-check QC route still refuses during a run.
      () => undefined,
    )
    return () => {
      current = false
    }
  }, [slug, projectReads])

  const runActive = project?.last_run?.status
    ? ['running', 'queued', 'paused'].includes(project.last_run.status)
    : false

  useEffect(() => {
    if (!runActive) return
    const timer = setInterval(() => setProjectReads((n) => n + 1), RUN_POLL_MS)
    return () => clearInterval(timer)
  }, [slug, runActive])

  const listening = queue !== null
  useEffect(() => {
    if (!listening) return
    const onKey = (e: KeyboardEvent) => {
      const step = e.key === 'j' || e.key === 'J' ? 1 : e.key === 'k' || e.key === 'K' ? -1 : 0
      if (!step || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target) || dialogOpen()) return
      setQueue((prev) => moved(prev, step))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [listening])

  const leaveQueue = (lineId: number) => {
    refreshRail()
    setQueue((prev) => without(prev, lineId))
    setCountReads((n) => n + 1)
  }

  const retranslated = () => {
    refreshRail()
    setReads((n) => n + 1)
    setCountReads((n) => n + 1)
  }

  const handleDraft = (lineId: number, text: string | null) => {
    setDrafts((prev) => {
      if (text === null) {
        if (!(lineId in prev)) return prev
        const next = { ...prev }
        delete next[lineId]
        return next
      }
      return { ...prev, [lineId]: text }
    })
  }

  const handleRecheckApplied = () => {
    refreshRail()
    setReads((n) => n + 1)
    setCountReads((n) => n + 1)
    setProjectReads((n) => n + 1)
  }

  if (!queue) return <PageWait title="Triage" error={failed && 'Could not load the queue.'} />
  const select = (id: number) => {
    setQueue((prev) => prev && { ...prev, selected: id })
    setReading(true)
  }
  const open = reading && queue.selected !== null

  const chips: Chip[] = [
    { key: 'all', label: 'All', count: counts?.total ?? queue.total },
    ...(counts?.groups.filter((g) => g.count > 0) ?? []).map((g) => ({
      key: g.key,
      label: g.label,
      count: g.count,
    })),
  ]
  const chipsNote = countsFailed && counts === null ? 'Could not load the reason counts.' : undefined

  const recheck = <QcRecheck key={slug} slug={slug} runActive={runActive} onApplied={handleRecheckApplied} />

  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5 max-[720px]:p-4">
      <div className={`flex flex-wrap items-start gap-x-4 gap-y-2 ${open ? 'max-[720px]:hidden' : ''}`}>
        <h1 className="whitespace-nowrap text-page font-semibold">Triage</h1>
        {recheck}
      </div>
      {empty ? (
        <Card className="flex-1">
          <EmptyState
            title="Nothing to triage"
            // A space keeps the line's room until the project is read, so a count that arrives does not push the title.
            note={accepted === null ? '\u00a0' : accepted > 0 && `${accepted.toLocaleString('en-US')} ${accepted === 1 ? 'line' : 'lines'} accepted`}
          >
            <Link to={`/p/${slug}/pipeline`} className={secondaryButton}>Go to Pipeline</Link>
          </EmptyState>
        </Card>
      ) : (
        <ListDetail
          open={open}
          onBack={() => setReading(false)}
          list={<NeedsList
            items={queue.items}
            total={queue.total}
            selectedId={queue.selected}
            onSelect={select}
            chips={chips}
            filter={picked}
            onFilter={filterBy}
            chipsNote={chipsNote}
            subFilter={picked === GLOSSARY && counts && counts.terms.length > 0 && (
              <select aria-label="Term" className={`${SELECT} mt-2 w-full`} value={term} onChange={(e) => filterBy(GLOSSARY, e.target.value)}>
                <option value="">All terms</option>
                {counts.terms.map((t) => (
                  <option key={t.term} value={t.term}>{`${t.count} ${t.term}${t.target ? `: ${t.target}` : ''}`}</option>
                ))}
              </select>
            )}
          />}
          detail={queue.selected !== null ? (
            <NeedsDetail
              slug={slug}
              lineId={queue.selected}
              draft={drafts[queue.selected] ?? null}
              onDraft={(text) => handleDraft(queue.selected!, text)}
              onDone={leaveQueue}
              onRetranslated={retranslated}
              terms={counts?.terms}
            />
          ) : null}
        />
      )}
      {/* Drafts live only on this page. */}
      <LeaveGuard when={Object.keys(drafts).length > 0} />
    </div>
  )
}
