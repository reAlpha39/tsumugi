import { useEffect, useRef, useState } from 'react'
import { Card } from '../components/common/Card'
import { FilterBar } from '../components/lines/FilterBar'
import type { AutofixNote } from '../components/lines/autofixMessage'
import { LineGrid, type LineGridHandle } from '../components/lines/LineGrid'
import { LineInspector } from '../components/lines/LineInspector'
import type { LineFilters } from '../components/lines/useLinePages'
import { useShellRefresh } from '../context'
import { getCharacters } from '../services/api'
import type { CharacterOut, LineOut } from '../types'

interface AllLinesPageProps {
  slug: string
  initialRect?: { width: number; height: number }
}

/** Every line of the project, for spot-checking and fixing by hand. */
export function AllLinesPage({ slug, initialRect }: AllLinesPageProps) {
  const refreshRail = useShellRefresh()
  const [filters, setFilters] = useState<LineFilters>({})
  const [active, setActive] = useState<LineOut | null>(null)
  const [updatedLine, setUpdatedLine] = useState<LineOut | null>(null)
  const [open, setOpen] = useState(false)
  const [characters, setCharacters] = useState<CharacterOut[]>([])
  // The grid owns auto-fix (Alt+Q and the pane's button share its path and its pending-line guard); the page relays it.
  const grid = useRef<LineGridHandle>(null)
  const [autofixing, setAutofixing] = useState<ReadonlySet<number>>(new Set())
  // What the pane's last Auto-fix click said, and the line it was about; it goes with the selection or the next change.
  const [autofixNote, setAutofixNote] = useState<(AutofixNote & { lineId: number }) | null>(null)
  const [noteFor, setNoteFor] = useState(active?.id)
  if (noteFor !== active?.id) {
    setNoteFor(active?.id)
    setAutofixNote(null)
  }

  useEffect(() => {
    let cancelled = false
    getCharacters(slug)
      .then((chars) => {
        if (!cancelled) setCharacters(chars)
      })
      .catch(() => {
        if (!cancelled) setCharacters([])
      })
    return () => {
      cancelled = true
    }
  }, [slug])

  const onActivate = (line: LineOut) => {
    setActive(line)
    setOpen(true)
  }

  const onInspectorLineChange = (line: LineOut) => {
    setActive((prev) => (prev?.id === line.id ? line : prev))
    setUpdatedLine(line)
    setAutofixNote(null)
    refreshRail() // a Fix or Dismiss can move the line out of Needs you, like the grid's own edits
  }

  // An auto-fix says its note after it has put its line here, so that note survives this clearing.
  const onGridLineChange = (line: LineOut) => {
    setActive((prev) => (prev?.id === line.id ? line : prev))
    setAutofixNote(null)
  }

  const isInspectorOpen = open && active !== null
  const activeCharacter = active?.character_id != null
    ? characters.find((c) => c.id === active.character_id)
    : undefined

  return (
    <div className="flex h-full min-h-0">
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-3 p-4">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="text-page font-semibold">All lines</h2>
          <p className="text-meta text-muted">Ctrl+Enter approve and next, Alt+Up / Down move, Alt+R re-translate, Alt+Q auto-fix</p>
        </div>
        <FilterBar slug={slug} filters={filters} onChange={(patch) => setFilters((prev) => ({ ...prev, ...patch }))} />
        <Card as="section" aria-label="Lines" className="flex min-h-0 flex-1 flex-col overflow-hidden">
          <LineGrid
            slug={slug}
            filters={filters}
            activeId={open ? active?.id ?? null : null}
            compact={isInspectorOpen}
            onActivate={onActivate}
            onLineChange={onGridLineChange}
            updatedLine={updatedLine}
            ref={grid}
            onAutofixingChange={setAutofixing}
            initialRect={initialRect}
          />
        </Card>
      </div>
      {isInspectorOpen && (
        <LineInspector
          slug={slug}
          line={active}
          character={activeCharacter}
          onClose={() => setOpen(false)}
          onLineChange={onInspectorLineChange}
          onAutofix={(target) =>
            void grid.current?.autofix(target, (note) => setAutofixNote(note && { ...note, lineId: target.id }))
          }
          autofixPending={autofixing.has(active.id)}
          autofixNote={autofixNote?.lineId === active.id ? autofixNote : null}
        />
      )}
    </div>
  )
}
