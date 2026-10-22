import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { NeedsDetail } from '../components/needs/NeedsDetail'
import { NeedsList } from '../components/needs/NeedsList'
import { useShellRefresh } from '../context'
import { getLines, getProject } from '../services/api'
import type { LineOut } from '../types'

interface Queue {
  items: LineOut[]
  total: number
}

/** J and K are plain letters inside a text box. */
function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && (target.isContentEditable || ['TEXTAREA', 'INPUT', 'SELECT'].includes(target.tagName))
}

/** The queue of lines the agents left for the person, and the one selected, side by side. */
export function NeedsYouPage({ slug }: { slug: string }) {
  const refreshRail = useShellRefresh()
  const [queue, setQueue] = useState<Queue | null>(null)
  const [selected, setSelected] = useState<number | null>(null)
  const [failed, setFailed] = useState(false)
  const [reads, setReads] = useState(0)
  const [accepted, setAccepted] = useState<number | null>(null)
  const empty = queue?.total === 0

  useEffect(() => {
    let current = true
    getLines(slug, { needs_you: true }).then(
      (page) => {
        if (!current) return
        setQueue({ items: page.items, total: page.total })
        setSelected((prev) => (page.items.some((item) => item.id === prev) ? prev : (page.items[0]?.id ?? null)))
        setFailed(false)
      },
      () => current && setFailed(true),
    )
    return () => {
      current = false
    }
  }, [slug, reads])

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

  const items = queue?.items
  useEffect(() => {
    if (!items) return
    const onKey = (e: KeyboardEvent) => {
      const step = e.key === 'j' || e.key === 'J' ? 1 : e.key === 'k' || e.key === 'K' ? -1 : 0
      if (!step || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return
      setSelected((prev) => {
        const next = items.findIndex((item) => item.id === prev) + step
        return items[next]?.id ?? prev
      })
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [items])

  const reload = () => setReads((n) => n + 1)

  const leaveQueue = (lineId: number) => {
    refreshRail()
    if (!queue) return
    const rest = queue.items.filter((item) => item.id !== lineId)
    const at = queue.items.findIndex((item) => item.id === lineId)
    setQueue({ items: rest, total: Math.max(0, queue.total - 1) })
    // The next line takes the place, or the previous one at the end; a selection the person moved is kept.
    setSelected((prev) => (prev === lineId ? (rest[Math.min(at, rest.length - 1)]?.id ?? null) : prev))
    if (rest.length === 0) reload() // the queue may hold more than one window of lines
  }

  const retranslated = () => {
    refreshRail()
    reload()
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
  return (
    <div className="flex h-full bg-surface">
      <NeedsList items={queue.items} total={queue.total} selectedId={selected} onSelect={setSelected} />
      <div className="min-w-0 flex-1 overflow-auto">
        {selected !== null && (
          <NeedsDetail key={selected} slug={slug} lineId={selected} onDone={leaveQueue} onRetranslated={retranslated} />
        )}
      </div>
    </div>
  )
}
