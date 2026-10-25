import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { Chip } from '../components/common/FilterChips'
import { NeedsDetail } from '../components/needs/NeedsDetail'
import { NeedsList } from '../components/needs/NeedsList'
import { useShellRefresh } from '../context'
import { getLines, getNeedsCounts, getProject } from '../services/api'
import type { LineOut, LinesParams, NeedsCounts } from '../types'

// The list and the selection live in one value, so every update (a load, a key, a finished action) is one
// functional step on the latest state and overlapping actions cannot overwrite each other.
interface Queue {
  items: LineOut[]
  total: number
  selected: number | null
}

/** J and K are plain letters inside a text box. */
function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && (target.isContentEditable || ['TEXTAREA', 'INPUT', 'SELECT'].includes(target.tagName))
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

  // The accepted total is only shown once the queue is empty.
  useEffect(() => {
    if (!empty) return
    let current = true
    getProject(slug).then(
      (project) => current && setAccepted(project.progress.accepted),
      () => {}, // without the number the message just omits it
    )
    return () => {
      current = false
    }
  }, [slug, empty])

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

  if (failed && !queue) return <p className="p-6 text-body text-crimson">Could not load the queue.</p>
  if (!queue) return null
  if (empty) {
    return (
      <div className="p-6 text-body">
        <h2 className="text-page font-semibold">Needs you</h2>
        <p className="mt-2">
          {accepted === null
            ? 'Nothing needs you.'
            : `Nothing needs you. ${accepted.toLocaleString('en-US')} ${accepted === 1 ? 'line' : 'lines'} accepted.`}
        </p>
        <Link to={`/p/${slug}/run`} className="mt-2 inline-block text-indigo underline">
          Go to Run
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
      <div>
        <h2 className="text-page font-semibold">Needs you</h2>
        <p className="text-body text-muted">
          {totalCount.toLocaleString('en-US')} {totalCount === 1 ? 'line' : 'lines'} the agents could not settle. Ctrl+Enter approves and moves on, Alt+R re-translates.
        </p>
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-[380px_1fr] gap-3.5">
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
