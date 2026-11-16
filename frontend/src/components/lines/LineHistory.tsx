import { useEffect, useMemo, useRef, useState, type JSX } from 'react'
import { getLineHistory } from '../../services/api'
import type { HistoryEntry } from '../../types'
import { HistoryEntryItem } from './HistoryEntryItem'
import { describeHistory } from './historyModel'

export function LineHistory({
  slug,
  lineId,
  refresh,
  onCount,
}: {
  slug: string
  lineId: number
  refresh?: unknown
  /** Told the number of entries each time they load. */
  onCount?: (count: number) => void
}): JSX.Element | null {
  const [entries, setEntries] = useState<HistoryEntry[] | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)

  const scope = `${slug}:${lineId}`
  const [toggled, setToggled] = useState({ scope, open: {} as Record<string, boolean> })
  const choices = toggled.scope === scope ? toggled.open : {}
  const isOpen = (id: string, index: number) => choices[id] ?? index === 0
  const toggle = (id: string, index: number) =>
    setToggled({ scope, open: { ...choices, [id]: !isOpen(id, index) } })

  const onCountRef = useRef(onCount)
  useEffect(() => { onCountRef.current = onCount })

  const views = useMemo(() => describeHistory(entries ?? []), [entries])

  useEffect(() => {
    let current = true
    getLineHistory(slug, lineId).then(
      (data) => {
        if (!current) return
        setEntries(data.entries)
        setLoadFailed(false)
        onCountRef.current?.(data.entries.length)
      },
      () => {
        if (!current) return
        setLoadFailed(true)
      },
    )
    return () => {
      current = false
    }
  }, [slug, lineId, refresh])

  if (loadFailed) {
    return <p className="text-body text-crimson">Could not load the history.</p>
  }

  if (entries === null) {
    return null
  }

  if (entries.length === 0) {
    return <p className="text-body text-muted">No history yet</p>
  }

  return (
    <ol aria-label="History" className="flex flex-col">
      {views.map((view, i) => (
        <HistoryEntryItem
          key={view.entry.id}
          view={view}
          open={isOpen(view.entry.id, i)}
          onToggle={() => toggle(view.entry.id, i)}
        />
      ))}
    </ol>
  )
}
