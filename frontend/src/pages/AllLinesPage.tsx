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

type AutofixNotes = Readonly<Record<number, AutofixNote>>

const withoutNotes = (notes: AutofixNotes, ids: Iterable<number>): AutofixNotes => {
  const next = { ...notes }
  let changed = false
  for (const id of ids) {
    if (id in next) {
      delete next[id]
      changed = true
    }
  }
  return changed ? next : notes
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
  // What the pane's Auto-fix clicks said, per line. A note goes when the inspector shows another line or closes, when its
  // line changes by another action, and when a new auto-fix on that line starts (from the pane or from Alt+Q).
  const shownId = open && active ? active.id : null
  const [autofixNotes, setAutofixNotes] = useState<AutofixNotes>({})
  const [notesFor, setNotesFor] = useState(shownId)
  if (notesFor !== shownId) {
    setNotesFor(shownId)
    setAutofixNotes({})
  }
  const forgetNotes = (ids: Iterable<number>) => setAutofixNotes((prev) => withoutNotes(prev, ids))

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
    forgetNotes([line.id])
    refreshRail() // a Fix or Dismiss can move the line out of Needs you, like the grid's own edits
  }

  // An auto-fix says its note after it has put its line here, so that note survives this clearing.
  const onGridLineChange = (line: LineOut) => {
    setActive((prev) => (prev?.id === line.id ? line : prev))
    forgetNotes([line.id])
  }

  const onAutofixingChange = (ids: ReadonlySet<number>) => {
    setAutofixing(ids)
    forgetNotes(ids)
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
            onAutofixingChange={onAutofixingChange}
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
            void grid.current?.autofix(target, (note) =>
              setAutofixNotes((prev) => (note ? { ...prev, [target.id]: note } : withoutNotes(prev, [target.id]))),
            )
          }
          autofixPending={autofixing.has(active.id)}
          autofixNote={autofixNotes[active.id] ?? null}
        />
      )}
    </div>
  )
}
