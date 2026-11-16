import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useAssistantChanges, useAssistantFocus } from '../components/assistant/assistantContext'
import { Card } from '../components/common/Card'
import { FilterBar } from '../components/lines/FilterBar'
import type { AutofixNote } from '../components/lines/autofixMessage'
import { LineGrid, type LineGridHandle, type ScrollTarget } from '../components/lines/LineGrid'
import { LineInspector } from '../components/lines/LineInspector'
import type { LineFilters } from '../components/lines/useLinePages'
import { useShellRefresh } from '../context'
import { ApiError, getCharacters, getLineDetail } from '../services/api'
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

const LINE_NUMBER = /^\d{1,15}$/ // 15 digits, like the server's #id search, keep the id inside SQLite's integer range

/** Every line of the project, for spot-checking and fixing by hand. */
export function AllLinesPage({ slug, initialRect }: AllLinesPageProps) {
  const refreshRail = useShellRefresh()
  const [params] = useSearchParams()
  // `?line=<id>` (a link from a log message) opens that line. The param stays in the URL, so a reload opens it again.
  const lineParam = params.get('line') || null // an empty `?line=` is no param
  const [lookupFailure, setLookupFailure] = useState<{ param: string; text: string } | null>(null)
  const [scrollTarget, setScrollTarget] = useState<ScrollTarget | null>(null)
  const [filters, setFilters] = useState<LineFilters>({})
  const [active, setActive] = useState<LineOut | null>(null)
  const [updatedLine, setUpdatedLine] = useState<LineOut | null>(null)
  const [open, setOpen] = useState(false)
  const [characters, setCharacters] = useState<CharacterOut[]>([])
  const [characterReads, setCharacterReads] = useState(0)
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
  useAssistantFocus({ line_id: shownId ?? undefined, file_id: filters.file_id })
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
  }, [slug, characterReads])

  // The grid reads its own rows again; the inspector's line and the characters are read here.
  useAssistantChanges(() => {
    setCharacterReads((n) => n + 1)
    if (!active) return
    getLineDetail(slug, active.id).then(
      ({ line }) => setActive((prev) => (prev?.id === line.id ? line : prev)),
      () => {}, // the inspector keeps the line it shows; the grid row is read again anyway
    )
  })

  useEffect(() => {
    if (lineParam === null || !LINE_NUMBER.test(lineParam)) return
    let cancelled = false
    getLineDetail(slug, Number(lineParam)).then(
      ({ line, position }) => {
        if (cancelled) return
        // Only its file (and Orphaned, for an orphan) stays filtered, so nothing hides the line.
        setFilters(line.status === 'orphaned' ? { file_id: line.file_id, status: 'orphaned' } : { file_id: line.file_id })
        setActive(line)
        setOpen(true)
        setScrollTarget({ index: position })
      },
      (err: unknown) => {
        if (cancelled) return
        const text = err instanceof ApiError && err.status === 404 ? `Line #${lineParam} was not found.` : `Could not open line #${lineParam}.`
        setLookupFailure({ param: lineParam, text })
      },
    )
    return () => {
      cancelled = true
    }
  }, [slug, lineParam])

  const notice =
    lineParam !== null && !LINE_NUMBER.test(lineParam)
      ? `"${lineParam}" is not a line number.`
      : lookupFailure?.param === lineParam
        ? lookupFailure.text
        : null

  const onActivate = (line: LineOut) => {
    setActive(line)
    setOpen(true)
  }

  const onInspectorLineChange = (line: LineOut) => {
    setActive((prev) => (prev?.id === line.id ? line : prev))
    setUpdatedLine(line)
    forgetNotes([line.id])
    refreshRail() // a Fix or Dismiss can move the line out of Triage, like the grid's own edits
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
        <div className="flex flex-wrap items-baseline gap-x-4">
          <h2 className="whitespace-nowrap text-page font-semibold">Scripts</h2>
          <p className="text-meta text-muted">Ctrl+Enter approve and next, Alt+Up / Down move, Alt+R re-translate, Alt+Q auto-fix</p>
        </div>
        {notice && (
          <p role="alert" className="text-body text-crimson">
            {notice}
          </p>
        )}
        <FilterBar slug={slug} filters={filters} onChange={(patch) => setFilters((prev) => ({ ...prev, ...patch }))} />
        <Card as="section" aria-label="Lines" className="@container flex min-h-0 flex-1 flex-col overflow-hidden">
          <LineGrid
            slug={slug}
            filters={filters}
            activeId={open ? active?.id ?? null : null}
            searching={filters.q ?? null}
            drafts={{}}
            onVisibleChange={() => {}}
            onOpen={(line) => onActivate(line)}
            onLineChange={onGridLineChange}
            updatedLine={updatedLine}
            scrollTarget={scrollTarget}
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
