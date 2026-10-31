import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useAssistantChanges, useAssistantFocus } from '../components/assistant/assistantContext'
import type { Chip } from '../components/common/FilterChips'
import { isTyping } from '../components/common/isTyping'
import { NeedsDetail } from '../components/needs/NeedsDetail'
import { NeedsList } from '../components/needs/NeedsList'
import { QcRecheck } from '../components/needs/QcRecheck'
import { RUN_POLL_MS, useShellRefresh } from '../context'
import { getLines, getNeedsCounts, getProject } from '../services/api'
import type { LineOut, LinesParams, NeedsCounts, ProjectOut } from '../types'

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
  const [queue, setQueue] = useState<Queue | null>(null)
  const [failed, setFailed] = useState(false)
  const [reads, setReads] = useState(0)
  const [accepted, setAccepted] = useState<number | null>(null)
  const [picked, setPicked] = useState('all')
  const [counts, setCounts] = useState<NeedsCounts | null>(null)
  const [countsFailed, setCountsFailed] = useState(false)
  const [countReads, setCountReads] = useState(0)
  const [drafts, setDrafts] = useState<Record<number, string>>({})
  const [project, setProject] = useState<ProjectOut | null>(null)
  const [projectReads, setProjectReads] = useState(0)
  const [projectFailed, setProjectFailed] = useState(false)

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
    const params: LinesParams = picked === 'all' ? { needs_you: true } : { needs_you: true, reason: picked }
    getLines(slug, params).then(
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
  }, [slug, reads, picked])

  useEffect(() => {
    let current = true
    getNeedsCounts(slug).then(
      (data) => {
        if (!current) return
        setCounts(data)
        setCountsFailed(false)
        setPicked((prev) => {
          if (prev === 'all') return prev
          const hasGroup = data.groups.some((g) => g.key === prev && g.count > 0)
          return hasGroup ? prev : 'all'
        })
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
        setProjectFailed(false)
      },
      () => current && setProjectFailed(true),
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
      if (!step || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return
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

  if (failed && !queue) return <p className="p-6 text-body text-crimson">Could not load the queue.</p>
  if (!queue) return null
  if (empty) {
    return (
      <div className="p-6 text-body">
        <h2 className="whitespace-nowrap text-page font-semibold">Triage</h2>
        <p className="mt-2">
          {accepted === null
            ? 'Nothing to triage.'
            : `Nothing to triage. ${accepted.toLocaleString('en-US')} ${accepted === 1 ? 'line' : 'lines'} accepted.`}
        </p>
        <div className="mt-4">
          <QcRecheck
            key={slug}
            slug={slug}
            record={project?.last_qc_recheck ?? null}
            noteFailed={projectFailed}
            runActive={runActive}
            onApplied={handleRecheckApplied}
          />
        </div>
        <Link to={`/p/${slug}/pipeline`} className="mt-4 inline-block text-indigo underline">
          Go to Pipeline
        </Link>
      </div>
    )
  }
  const select = (id: number) => setQueue((prev) => prev && { ...prev, selected: id })

  const chips: Chip[] = [
    { key: 'all', label: 'All', count: counts?.total ?? queue.total },
    ...(counts?.groups.filter((g) => g.count > 0) ?? []).map((g) => ({
      key: g.key,
      label: g.label,
      count: g.count,
    })),
  ]
  const chipsNote = countsFailed && counts === null ? 'Could not load the reason counts.' : undefined
  const totalCount = counts?.total ?? queue.total

  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5">
      <div className="flex flex-col gap-2">
        <h2 className="whitespace-nowrap text-page font-semibold">Triage</h2>
        <p className="text-body text-muted">
          {totalCount.toLocaleString('en-US')} {totalCount === 1 ? 'line' : 'lines'} the agents could not settle. Ctrl+Enter approves and moves on, Alt+R re-translates, Alt+Q auto-fixes.
        </p>
        <QcRecheck
          key={slug}
          slug={slug}
          record={project?.last_qc_recheck ?? null}
          noteFailed={projectFailed}
          runActive={runActive}
          onApplied={handleRecheckApplied}
        />
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-[280px_minmax(0,1fr)] xl:grid-cols-[380px_minmax(0,1fr)] gap-3.5">
        <NeedsList
          items={queue.items}
          total={queue.total}
          selectedId={queue.selected}
          onSelect={select}
          chips={chips}
          filter={picked}
          onFilter={setPicked}
          chipsNote={chipsNote}
        />
        {queue.selected !== null ? (
          <NeedsDetail
            key={queue.selected}
            slug={slug}
            lineId={queue.selected}
            draft={drafts[queue.selected] ?? null}
            onDraft={(text) => handleDraft(queue.selected!, text)}
            onDone={leaveQueue}
            onRetranslated={retranslated}
          />
        ) : null}
      </div>
    </div>
  )
}
