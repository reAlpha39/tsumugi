import { useEffect, useRef, useState } from 'react'
import { useBlocker, useSearchParams } from 'react-router'
import { useAssistantChanges, useAssistantFocus } from '../components/assistant/assistantContext'
import type { AutofixNote } from '../components/lines/autofixMessage'
import { LineCard } from '../components/lines/LineCard'
import { LineGrid, type LineGridHandle, type ScrollTarget } from '../components/lines/LineGrid'
import { LinesCard } from '../components/lines/LinesCard'
import { ProjectSearch } from '../components/lines/ProjectSearch'
import { SceneList } from '../components/lines/SceneList'
import { UnsavedPrompt } from '../components/settings/UnsavedPrompt'
import { sceneProgress } from '../components/lines/scriptsModel'
import { useScriptsUrl } from '../components/lines/useScriptsUrl'
import { useShellRefresh } from '../context'
import { ApiError, getFiles, getLineCounts, getLineDetail } from '../services/api'
import type { FileOut, LineOut } from '../types'

interface AllLinesPageProps {
  slug: string
  initialRect?: { width: number; height: number }
}

type AutofixNotes = Readonly<Record<number, AutofixNote>>

const without = <T,>(record: Readonly<Record<number, T>>, ids: Iterable<number>): Readonly<Record<number, T>> => {
  const next = { ...record }
  let changed = false
  for (const id of ids) {
    if (id in next) {
      delete next[id]
      changed = true
    }
  }
  return changed ? next : record
}

const LINE_NUMBER = /^\d{1,15}$/ // 15 digits, like the server's #id search, keep the id inside SQLite's integer range
const ID_SEARCH = /^#(\d{1,15})$/
const n = (value: number) => value.toLocaleString('en-US')

const rowButton = (id: number) => document.querySelector<HTMLElement>(`[data-index] button[aria-label$="(#${id})"]`)

/** Every scene and line of the project: browse, search and fix lines one at a time in the line card. */
export function AllLinesPage({ slug, initialRect }: AllLinesPageProps) {
  const refreshRail = useShellRefresh()
  const url = useScriptsUrl()
  const [params] = useSearchParams()
  const lineParam = params.get('line') || null // raw, so a bad id can be named; an empty `?line=` is no param
  const [files, setFiles] = useState<FileOut[] | null>(null)
  const [filesFailed, setFilesFailed] = useState(false)
  const [fileReads, setFileReads] = useState(0)
  const [matches, setMatches] = useState<{ files: Record<string, number> } | null>(null)
  const [narrow, setNarrow] = useState<{ q: string; id: number | null }>({ q: '', id: null })
  const narrowId = narrow.q === url.q ? narrow.id : null
  const [active, setActive] = useState<LineOut | null>(null)
  const [focusEditor, setFocusEditor] = useState(false)
  const [orphanLink, setOrphanLink] = useState<number | null>(null) // the file a link to an orphan opened, under Orphaned
  const [drafts, setDrafts] = useState<Readonly<Record<number, string>>>({})
  const [updatedLine, setUpdatedLine] = useState<LineOut | null>(null)
  const [scrollTarget, setScrollTarget] = useState<ScrollTarget | null>(null)
  const [linkResets, setLinkResets] = useState(0) // a looked-up line clears the chips, so nothing hides it
  const [lookupFailure, setLookupFailure] = useState<{ param: string; text: string } | null>(null)
  const visible = useRef<readonly LineOut[]>([])
  const root = useRef<HTMLDivElement>(null)
  // On a phone one card shows at a time. The line view follows the open line, so a wider screen never keeps a stale view.
  const [listView, setListView] = useState<'scenes' | 'lines'>(() => (url.fileId !== null || url.lineId !== null || url.q ? 'lines' : 'scenes'))
  // The grid owns auto-fix (Alt+Q and the card's buttons share its path and its pending-line guard); the page relays it.
  const grid = useRef<LineGridHandle>(null)
  const [autofixing, setAutofixing] = useState<ReadonlySet<number>>(new Set())
  const [autofixNotes, setAutofixNotes] = useState<AutofixNotes>({})
  // The router moves the URL in a transition, a frame after a click opens a line; until it does, the clicked line stays
  // shown, so the card is never dropped and mounted again between two lines.
  const [opening, setOpening] = useState<{ id: number; from: number | null } | null>(null)
  if (opening && opening.from !== url.lineId) setOpening(null)
  // A line the URL names that is not the one shown is being looked up: the card shows the line it has until that arrives
  // (a failed or impossible lookup closes it), so Back and a log link swap the line without a frame of no card.
  const lookingUp =
    url.lineId !== null && active !== null && active.id !== url.lineId && LINE_NUMBER.test(String(url.lineId)) && lookupFailure?.param !== String(url.lineId)
  const shownId = active !== null && (active.id === url.lineId || active.id === opening?.id || lookingUp) ? active.id : null
  const [notesFor, setNotesFor] = useState(shownId)
  if (notesFor !== shownId) {
    setNotesFor(shownId)
    setAutofixNotes({})
  }
  const forgetNotes = (ids: Iterable<number>) => setAutofixNotes((prev) => without(prev, ids))

  const sorted = files ? [...files].sort((a, b) => a.relative_path.localeCompare(b.relative_path)) : null
  const fileId = url.fileId ?? sorted?.[0]?.id ?? null
  const file = files?.find((f) => f.id === fileId) ?? null
  // A link to an orphan applies to the scene it opened; once another scene is the one shown it is forgotten, in the same
  // render the scene changes in, so the lines card starts the new scene once.
  const [fileSeen, setFileSeen] = useState(fileId)
  if (fileSeen !== fileId) {
    setFileSeen(fileId)
    if (orphanLink !== null && orphanLink !== fileId) setOrphanLink(null)
  }
  const searching = url.q !== ''
  const open = shownId !== null ? active : null
  // A line opened any way (a link, a #id search, a click at desktop width) closes back to the lines, never the scenes.
  if (open && listView !== 'lines') setListView('lines')
  const view = open ? 'line' : listView
  const phoneOnly = (card: string) => (view === card ? '' : 'max-[720px]:hidden')
  useAssistantFocus({ line_id: open?.id, file_id: fileId ?? undefined })

  useEffect(() => {
    let current = true
    getFiles(slug).then(
      (list) => { if (current) { setFiles(list); setFilesFailed(false) } },
      () => { if (current) setFilesFailed(true) },
    )
    return () => { current = false }
  }, [slug, fileReads])

  useEffect(() => {
    if (!url.q) return
    let current = true
    getLineCounts(slug, { q: url.q }).then(
      (counts) => { if (current) setMatches({ files: counts.files }) },
      () => { if (current) setMatches({ files: {} }) },
    )
    return () => { current = false }
  }, [slug, url.q, fileReads])
  // The matches of the search before stay in the list until the counts of the new one land; a cleared search drops them.
  if (!searching && matches) setMatches(null)
  const sceneMatches = searching ? matches?.files ?? {} : null

  // A line named in the URL (a log's #id link, a reload, Ctrl+Enter's next line) is looked up unless it is the one shown.
  useEffect(() => {
    if (url.lineId === null || active?.id === url.lineId || !LINE_NUMBER.test(String(url.lineId))) return
    let cancelled = false
    const id = url.lineId
    getLineDetail(slug, id).then(
      ({ line, position }) => {
        if (cancelled) return
        setActive(line)
        if (url.q) return
        if (line.file_id !== fileId) url.setFile(line.file_id)
        setOrphanLink(line.status === 'orphaned' ? line.file_id : null)
        setLinkResets((k) => k + 1) // the position below is the line's place with no chip on
        setScrollTarget({ index: position })
      },
      (err: unknown) => {
        if (cancelled) return
        const text = err instanceof ApiError && err.status === 404 ? `Line #${id} was not found.` : `Could not open line #${id}.`
        setLookupFailure({ param: String(id), text })
      },
    )
    return () => { cancelled = true }
    // oxlint-disable-next-line react-hooks/exhaustive-deps -- runs when the URL names another line, not on every scene change
  }, [slug, url.lineId])

  // A search of exactly #<id> opens that line when it exists.
  useEffect(() => {
    const id = ID_SEARCH.exec(url.q)?.[1]
    if (!id) return
    let cancelled = false
    getLineDetail(slug, Number(id)).then(
      ({ line }) => { if (!cancelled) { setActive(line); url.setLine(line.id) } },
      () => {}, // the search itself says there is no such line
    )
    return () => { cancelled = true }
    // oxlint-disable-next-line react-hooks/exhaustive-deps -- once per search
  }, [slug, url.q])

  useAssistantChanges(() => {
    setFileReads((k) => k + 1)
    if (!open) return
    getLineDetail(slug, open.id).then(
      ({ line }) => setActive((prev) => (prev?.id === line.id ? line : prev)),
      () => {}, // the card keeps the line it shows; the grid row is read again anyway
    )
  })

  function openLine(line: LineOut, editor: boolean) {
    setActive(line)
    setFocusEditor(editor)
    if (url.lineId === line.id) return
    setOpening({ id: line.id, from: url.lineId })
    url.setLine(line.id)
  }

  function closeLine() {
    const id = open?.id
    url.setLine(null)
    if (id !== undefined) rowButton(id)?.focus()
  }

  // Esc anywhere outside the search box and the card (which handle their own) closes the card.
  const closeRef = useRef(closeLine)
  useEffect(() => { closeRef.current = closeLine })
  useEffect(() => {
    if (!open) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented || e.isComposing) return
      if (document.querySelector('[role="alertdialog"]')) return // Esc answers the open prompt (Stay), not the card
      // Esc in the assistant panel or another part of the shell is not about this card.
      if (e.target instanceof Node && e.target !== document.body && !root.current?.contains(e.target)) return
      closeRef.current()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [open])

  // Drafts live only on this page: leaving it (another page, a reload) asks first.
  const unsaved = Object.keys(drafts).length > 0
  const blocker = useBlocker(({ currentLocation, nextLocation }) => unsaved && currentLocation.pathname !== nextLocation.pathname)
  useEffect(() => {
    if (!unsaved) return
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [unsaved])

  function onSaved(line: LineOut) {
    setActive((prev) => (prev?.id === line.id ? line : prev))
    setUpdatedLine(line)
    forgetNotes([line.id])
    refreshRail()
    setFileReads((k) => k + 1) // the scene's progress and Triage count move with the line
  }

  function onApproveNext(line: LineOut) {
    const rows = visible.current
    const next = rows[rows.findIndex((row) => row.id === line.id) + 1]
    if (!next) return // the last visible line: stay on it
    openLine(next, true)
    requestAnimationFrame(() => rowButton(next.id)?.scrollIntoView?.({ block: 'nearest' }))
  }

  function onDraft(text: string | null) {
    if (!open) return
    const id = open.id
    setDrafts((prev) => (text === null ? without(prev, [id]) : { ...prev, [id]: text }))
  }

  function selectScene(id: number) {
    setListView('lines')
    if (id === fileId) return
    url.setFile(id)
    url.setLine(null) // the open line belongs to the scene left behind
  }

  function narrowTo(id: number | null) {
    setNarrow({ q: url.q, id })
    setListView('lines')
    if (id !== null && open && open.file_id !== id) url.setLine(null)
  }

  const notice =
    lineParam !== null && !LINE_NUMBER.test(lineParam)
      ? `"${lineParam}" is not a line number.`
      : lookupFailure?.param === lineParam
        ? lookupFailure.text
        : null

  const totals = (files ?? []).reduce(
    (sum, f) => ({ lines: sum.lines + f.lines, accepted: sum.accepted + sceneProgress(f).accepted, triage: sum.triage + f.triage }),
    { lines: 0, accepted: 0, triage: 0 },
  )
  const narrowFile = files?.find((f) => f.id === narrowId)
  const matchTotal = sceneMatches ? Object.values(sceneMatches).reduce((sum, count) => sum + count, 0) : 0
  const matchScenes = sceneMatches ? Object.values(sceneMatches).filter((count) => count > 0).length : 0
  const shownMatches = narrowId !== null ? sceneMatches?.[String(narrowId)] ?? 0 : matchTotal
  const title = searching ? `"${url.q}" in ${narrowFile ? narrowFile.relative_path : 'all scenes'}` : file?.relative_path ?? 'Scenes'
  const subtitle = searching
    ? matches === null
      ? ''
      : shownMatches === 0
        ? 'No lines match'
        : `${n(shownMatches)} ${shownMatches === 1 ? 'line' : 'lines'} in ${narrowFile ? 1 : n(matchScenes)} ${narrowFile || matchScenes === 1 ? 'scene' : 'scenes'}`
    : file
      ? `${n(sceneProgress(file).accepted)} of ${n(file.lines)} accepted, ${n(file.triage)} in Triage`
      : ''

  // ponytail: a fixed floor, so a short window (a phone in landscape) scrolls the page instead of squeezing the rows to nothing.
  const cards = open
    ? 'grid-cols-[300px_minmax(0,1fr)_380px] max-xl:grid-cols-[minmax(0,1fr)_360px]'
    : 'grid-cols-[300px_minmax(0,1fr)] max-xl:grid-cols-[240px_minmax(0,1fr)]'

  return (
    <div ref={root} data-view={view} className="flex h-full min-h-0 flex-col gap-4 p-6 max-[720px]:p-4">
      <header className={`flex flex-wrap items-end justify-between gap-x-6 gap-y-3 ${view === 'line' ? 'max-[720px]:hidden' : ''}`}>
        <div className="min-w-0">
          <h2 className="text-page font-semibold">Scripts</h2>
          {files && (
            <p className="text-meta text-muted">
              {n(totals.lines)} {totals.lines === 1 ? 'line' : 'lines'} in {n(files.length)} {files.length === 1 ? 'scene' : 'scenes'}. {n(totals.accepted)} accepted, {n(totals.triage)} in Triage.
            </p>
          )}
        </div>
        <ProjectSearch
          value={url.q}
          onCommit={(q) => { url.setQuery(q); if (q) setListView('lines') }}
          className="w-[380px] max-xl:w-[360px] max-[720px]:w-full!"
        />
      </header>
      {notice && <p role="alert" className="text-body text-crimson">{notice}</p>}
      <div className={`grid min-h-[480px] flex-1 gap-4 ${cards} max-[720px]:grid-cols-1!`}>
        <div className={`flex min-h-0 flex-col *:flex-1 ${open ? 'max-xl:hidden' : ''} ${phoneOnly('scenes')}`}>
          <SceneList
            files={sorted}
            failed={filesFailed}
            selectedId={fileId}
            matches={sceneMatches}
            narrowId={narrowId}
            onSelect={selectScene}
            onNarrow={narrowTo}
          />
        </div>
        <LinesCard
          slug={slug}
          scope={{ fileId: searching ? null : fileId, q: url.q, narrowId }}
          title={title}
          subtitle={subtitle}
          onClearSearch={() => url.setQuery('')}
          initialStatus={!searching && orphanLink === fileId ? 'orphaned' : undefined}
          backLabel={searching ? 'Matching scenes' : 'Scenes'}
          onBack={() => setListView('scenes')}
          className={phoneOnly('lines')}
          refreshKey={fileReads}
          resetKey={linkResets}
        >
          {(filters, onTotalChange) =>
            (searching || fileId !== null) && (
              <LineGrid
                slug={slug}
                filters={filters}
                activeId={open?.id ?? null}
                searching={searching ? url.q : null}
                drafts={drafts}
                onOpen={openLine}
                onVisibleChange={(rows) => { visible.current = rows }}
                onTotalChange={onTotalChange}
                onLineChange={(line) => { setActive((prev) => (prev?.id === line.id ? line : prev)); forgetNotes([line.id]) }}
                updatedLine={updatedLine}
                scrollTarget={scrollTarget}
                ref={grid}
                onAutofixingChange={(ids) => { setAutofixing(ids); forgetNotes(ids) }}
                initialRect={initialRect}
              />
            )
          }
        </LinesCard>
        {open && (
          <LineCard
            slug={slug}
            line={open}
            draft={drafts[open.id] ?? null}
            searching={searching}
            backLabel={searching ? 'Search results' : open.file_path}
            onDraft={onDraft}
            onClose={closeLine}
            onSaved={onSaved}
            onApproveNext={onApproveNext}
            onAutofix={(target) =>
              void grid.current?.autofix(target, (note) =>
                setAutofixNotes((prev) => (note ? { ...prev, [target.id]: note } : without(prev, [target.id]))),
              )
            }
            autofixPending={autofixing.has(open.id)}
            autofixNote={autofixNotes[open.id] ?? null}
            onOpenInScene={() => {
              const target = open
              url.setQuery('')
              url.setFile(target.file_id)
              url.setLine(target.id)
              getLineDetail(slug, target.id).then(({ position }) => setScrollTarget({ index: position }), () => {})
            }}
            focusEditor={focusEditor}
          />
        )}
      </div>
      {blocker.state === 'blocked' && <UnsavedPrompt onStay={blocker.reset} onDiscard={blocker.proceed} />}
    </div>
  )
}
