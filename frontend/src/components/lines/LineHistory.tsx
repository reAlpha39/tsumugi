import { useEffect, useMemo, useRef, useState, type JSX } from 'react'
import { getLineHistory } from '../../services/api'
import { historyKey, takeRead } from '../../services/primedReads'
import type { HistoryEntry } from '../../types'
import { HistoryEntryItem } from './HistoryEntryItem'
import { describeHistory } from './historyModel'
import { NoticeBox } from '../common/NoticeBox'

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
  const scope = `${slug}:${lineId}`
  // What was read, and for which line. The entries of the line before stay on screen (busy) until this line's arrive.
  const [loaded, setLoaded] = useState<{ scope: string; entries: HistoryEntry[] } | null>(null)
  const [failedScope, setFailedScope] = useState<string | null>(null)
  const entries = loaded?.entries ?? null
  const busy = loaded !== null && loaded.scope !== scope

  const shownScope = loaded?.scope ?? scope
  const [toggled, setToggled] = useState({ scope, open: {} as Record<string, boolean> })
  const choices = toggled.scope === shownScope ? toggled.open : {}
  const isOpen = (id: string, index: number) => choices[id] ?? index === 0
  const toggle = (id: string, index: number) =>
    setToggled({ scope: shownScope, open: { ...choices, [id]: !isOpen(id, index) } })

  const onCountRef = useRef(onCount)
  const readScopeRef = useRef<string | null>(null)
  useEffect(() => { onCountRef.current = onCount })

  const views = useMemo(() => describeHistory(entries ?? []), [entries])

  useEffect(() => {
    let current = true
    // A read primed with the detail is taken only when this line first shows; a refresh must read after the change.
    const primed = takeRead<{ entries: HistoryEntry[] }>(historyKey(slug, lineId))
    const firstShow = readScopeRef.current !== scope
    readScopeRef.current = scope
    const read = (firstShow ? primed : undefined) ?? getLineHistory(slug, lineId)
    read.then(
      (data) => {
        if (!current) return
        setLoaded({ scope, entries: data.entries })
        setFailedScope(null)
        onCountRef.current?.(data.entries.length)
      },
      () => {
        if (!current) return
        setFailedScope(scope)
      },
    )
    return () => {
      current = false
    }
  }, [slug, lineId, scope, refresh])

  if (failedScope === scope) {
    return <NoticeBox tone="error">Could not load the history.</NoticeBox>
  }

  if (entries === null) {
    return null
  }

  if (entries.length === 0) {
    return <p aria-busy={busy || undefined} className={`text-body text-muted ${busy ? 'opacity-55' : ''}`}>No history yet</p>
  }

  return (
    <ol aria-label="History" aria-busy={busy || undefined} className={`flex flex-col ${busy ? 'opacity-55' : ''}`}>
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
