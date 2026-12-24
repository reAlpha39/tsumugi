import { useVirtualizer } from '@tanstack/react-virtual'
import { Circle, CircleCheck, Diamond, Flag, Hexagon, MessageSquareText, OctagonAlert, Square, Triangle, TriangleAlert, type LucideIcon } from 'lucide-react'
import { useEffect, useImperativeHandle, useRef, useState, type KeyboardEvent, type Ref } from 'react'
import { useShellRefresh } from '../../context'
import { ApiError, autofixLine, retranslateLine } from '../../services/api'
import type { LineOut, LineStatus } from '../../types'
import { useAssistantChanges } from '../assistant/assistantContext'
import { MaskedText } from '../common/MaskedText'
import { agentNote, isEditable } from './scriptsModel'
import { autofixKeptMessage, type AutofixNote } from './autofixMessage'
import { useLinePages, type LineFilters } from './useLinePages'
import { NoticeBox } from '../common/NoticeBox'
import { showError } from '../common/toast'

const ROW_HEIGHT = 64
const STATUS: Record<LineStatus, { label: string; Icon: LucideIcon }> = {
  untranslated: { label: 'Untranslated', Icon: Circle }, drafted: { label: 'Drafted', Icon: Triangle }, accepted: { label: 'Accepted', Icon: Square }, reviewed: { label: 'Edited', Icon: Diamond }, approved: { label: 'Approved', Icon: CircleCheck }, orphaned: { label: 'Orphaned', Icon: Hexagon },
}
function Mark({ Icon, label, color }: { Icon: LucideIcon; label: string; color: string }) {
 return <span role="img" aria-label={label} title={label} className={color}><Icon aria-hidden="true" className="size-4" /></span>
}
function Highlight({ text, query }: { text: string; query: string | null }) {
 if (!query) return <MaskedText text={text} />
 const i = text.toLocaleLowerCase().indexOf(query.toLocaleLowerCase())
 if (i < 0) return <MaskedText text={text} />
 return <><MaskedText text={text.slice(0, i)} /><mark className="bg-ochre-tint">{text.slice(i, i + query.length)}</mark><Highlight text={text.slice(i + query.length)} query={query} /></>
}
function RowCells({ line, draft, searching }: { line: LineOut; draft: string | undefined; searching: string | null }) {
 const { label, Icon } = STATUS[line.status]; const text = draft ?? line.translation
 const note = draft !== undefined && draft !== (line.translation ?? '') ? 'Unsaved edit' : agentNote(line.last_stage)
 return <>
 <div className="max-[720px]:flex max-[720px]:items-baseline max-[720px]:gap-3"><button type="button" aria-label={`Open line ${line.ordinal} (#${line.id})`} className="text-body max-[720px]:text-meta max-[720px]:text-muted">{line.ordinal}</button><p className="text-meta text-muted">#{line.id}</p>{line.speaker_raw && <span aria-hidden="true" data-speaker={line.speaker_raw} className="hidden min-w-0 truncate text-meta text-muted max-[720px]:block max-[720px]:after:content-[attr(data-speaker)]" />}</div>
 <div className="min-w-0 max-[720px]:col-start-1">{searching && <p className="truncate text-meta text-indigo" title={line.file_path}>{line.file_path}</p>}{line.speaker_raw && <p className="text-meta text-muted max-[720px]:hidden">{line.speaker_raw}</p>}<p lang="ja" className="whitespace-pre-wrap text-jp"><Highlight text={line.source} query={searching} /></p></div>
 <div className="min-w-0 max-[720px]:col-start-1">{line.speaker_raw && <p className={`text-meta ${line.speaker_en ? 'text-muted' : 'text-ochre-ink'}`}>{line.speaker_en || 'No English name'}</p>}<p className={`whitespace-pre-wrap text-body ${text === null ? 'text-muted' : ''}`}>{text !== null ? <Highlight text={text} query={searching} /> : 'Not translated yet'}</p>{note && <p className={`text-meta ${note === 'Unsaved edit' ? 'text-ochre-ink' : 'text-muted'}`}>{note}</p>}</div>
 <div className="flex flex-col gap-1 max-[720px]:col-start-2 max-[720px]:row-span-3 max-[720px]:row-start-1"><Mark Icon={Icon} label={label} color="text-muted" />{line.qc_status === 'warning' && <Mark Icon={TriangleAlert} label={`QC warning: ${line.qc_issues.map(i => i.message).join('\n')}`} color="text-ochre-ink" />}{line.qc_status === 'error' && <Mark Icon={OctagonAlert} label={`QC error: ${line.qc_issues.map(i => i.message).join('\n')}`} color="text-crimson" />}{line.flags.length > 0 && <Mark Icon={Flag} label={`Flagged: ${line.flags.map(f => f.note).join('\n')}`} color="text-ochre-ink" />}{line.note && <Mark Icon={MessageSquareText} label={`Agent note: ${line.note}`} color="text-muted" />}</div>
 </>
}

function failureMessage(failure: string, err: unknown): string {
  const detail = err instanceof ApiError ? err.detail : undefined
  return detail ? `${failure} ${detail}` : failure
}

export interface LineGridHandle {
  /** Auto-fixes the line. Its kept or failed note goes to the grid's banners, or to `report` when the caller shows it itself. */
  autofix: (line: LineOut, report?: (note: AutofixNote | null) => void) => Promise<void>
}

/** A row to bring into view once the window under the current filters has loaded. A new object asks again. */
export interface ScrollTarget {
  index: number
}

interface LineGridProps {
  slug: string
  filters: LineFilters
  activeId?: number | null
  searching: string | null
  drafts: Readonly<Record<number, string>>
  onOpen: (line: LineOut, focusEditor: boolean) => void
  onVisibleChange: (lines: readonly LineOut[]) => void
  onTotalChange?: (total: number) => void
  onLineChange?: (line: LineOut) => void
  updatedLine?: LineOut | null
  scrollTarget?: ScrollTarget | null
  /** What the page may call on the grid: the same auto-fix path as Alt+Q, with the same pending-line guard. */
  ref?: Ref<LineGridHandle>
  /** The lines with an auto-fix call in flight, said each time that set changes. */
  onAutofixingChange?: (ids: ReadonlySet<number>) => void
  /** Test hook: jsdom has no layout, so the viewport size is given here. */
  initialRect?: { width: number; height: number }
}

/** Every line of the project in a virtualised read-only grid. */
export function LineGrid({ slug, filters, activeId, searching, drafts, onOpen, onVisibleChange, onTotalChange, onLineChange, updatedLine, scrollTarget, ref, onAutofixingChange, initialRect }: LineGridProps) {
  const refreshRail = useShellRefresh()
  const { rows, total, loaded, busy, failed, rowAt, ensure, replace, refetch } = useLinePages(slug, filters)
  useAssistantChanges(refetch)
  const replaceLine = (line: LineOut) => {
    replace(line)
    onLineChange?.(line)
  }

  useEffect(() => {
    if (updatedLine) replace(updatedLine)
  }, [updatedLine, replace])
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null) // a kept auto-fix: said quietly, it is not a failure
  // A kept note is about the line it came from, so it goes when another line becomes the active one.
  const [noticeFor, setNoticeFor] = useState(activeId)
  if (noticeFor !== activeId) {
    setNoticeFor(activeId)
    setNotice(null)
  }
  const scroller = useRef<HTMLDivElement>(null)
  // The lines with an auto-fix call in flight: a second Alt+Q or click on one would only repeat the call.
  const autofixing = useRef(new Set<number>())

  // oxlint-disable-next-line react/incompatible-library -- nothing memoized here depends on the virtualizer's functions
  const virtualizer = useVirtualizer({
    count: total,
    getScrollElement: () => scroller.current,
    estimateSize: () => ROW_HEIGHT,
    overscan: 8,
    initialRect,
  })
  const onVisibleRef = useRef(onVisibleChange)
  onVisibleRef.current = onVisibleChange
  const onTotalRef = useRef(onTotalChange)
  onTotalRef.current = onTotalChange
  useEffect(() => { if (loaded) onVisibleRef.current(rows) }, [loaded, rows])
  useEffect(() => { if (loaded) onTotalRef.current?.(total) }, [loaded, total])
  const items = virtualizer.getVirtualItems()
  const first = items[0]?.index ?? 0
  const last = items.length ? items[items.length - 1].index : -1
  useEffect(() => {
    if (loaded && last >= first) void ensure(first, last) // the old filters' window says nothing of the new ones' pages
  }, [ensure, loaded, first, last])

  // Once the rows of another filter set have landed (never before: they stay up, busy, until then) the list starts at its top.
  const filtersKey = JSON.stringify(filters)
  const toppedFor = useRef(filtersKey)
  useEffect(() => {
    if (!loaded || toppedFor.current === filtersKey) return
    toppedFor.current = filtersKey
    if (scroller.current) scroller.current.scrollTop = 0
  }, [loaded, filtersKey])

  // The target waits for the window of its filters (`loaded` is false while they load), then scrolls once.
  const scrolledTo = useRef<ScrollTarget | null>(null)
  // The list size and viewport height the jump was made with; `null` once the person scrolls, types or clicks.
  const jump = useRef<{ target: ScrollTarget; size: number; viewport: number } | null>(null)
  const totalSize = virtualizer.getTotalSize()
  const viewport = virtualizer.scrollRect?.height ?? 0
  useEffect(() => {
    if (!scrollTarget || !loaded || scrolledTo.current === scrollTarget || scrollTarget.index >= total) return
    scrolledTo.current = scrollTarget
    jump.current = { target: scrollTarget, size: totalSize, viewport }
    virtualizer.scrollToIndex(scrollTarget.index, { align: 'center' })
  }, [scrollTarget, loaded, total, totalSize, viewport, virtualizer])
  // The jump used estimated row heights and the viewport of the moment. When the rows it brought in are measured, or the
  // viewport settles, the target moves, so the jump is made again until the person takes over (at the end of the list
  // the first jump left the last row about 16px cut off).
  useEffect(() => {
    const made = jump.current
    if (!made || (totalSize === made.size && viewport === made.viewport)) return
    made.size = totalSize
    made.viewport = viewport
    virtualizer.scrollToIndex(made.target.index, { align: 'center' })
  }, [totalSize, viewport, virtualizer])

  async function run(failure: string, action: () => Promise<boolean | void>): Promise<boolean> {
    setError(null)
    setNotice(null)
    try {
      return (await action()) !== false
    } catch (err) {
      showError(failureMessage(failure, err))
      return false
    }
  }

  const retranslate = (line: LineOut) =>
    run('Could not re-translate the line.', async () => {
      replaceLine(await retranslateLine(slug, line.id))
      refreshRail()
    })

  async function autofix(line: LineOut, report?: (note: AutofixNote | null) => void) {
    if (autofixing.current.has(line.id)) return
    autofixing.current.add(line.id)
    onAutofixingChange?.(new Set(autofixing.current))
    const say =
      report ??
      ((note: AutofixNote | null) => {
        if (note?.kind === 'failed') setError(note.text)
        if (note?.kind === 'kept') setNotice(note.text)
      })
    setError(null)
    setNotice(null)
    report?.(null)
    try {
      const res = await autofixLine(slug, line.id)
      replaceLine(res.line)
      refreshRail()
      if (res.outcome === 'kept') say({ kind: 'kept', text: autofixKeptMessage(res.note) })
    } catch (err) {
      say({ kind: 'failed', text: failureMessage('Could not auto-fix the line.', err) })
    } finally {
      autofixing.current.delete(line.id)
      onAutofixingChange?.(new Set(autofixing.current))
    }
  }
  useImperativeHandle(ref, () => ({ autofix }))

  const pendingFocus = useRef<{ index: number } | null>(null)
  useEffect(() => { pendingFocus.current = null }, [slug, filtersKey])

  function focusRow(index: number) {
    if (index < 0 || index >= total) return
    const target = { index }
    pendingFocus.current = target
    void ensure(index, index)
    virtualizer.scrollToIndex(index)
    const find = () => scroller.current?.querySelector<HTMLElement>(`[data-index="${index}"] button`)
    const box = find()
    if (box) { box.focus(); pendingFocus.current = null }
    else requestAnimationFrame(() => { if (pendingFocus.current !== target) return; const next = find(); if (next) { next.focus(); pendingFocus.current = null } }) // the row is scrolled into view first
  }

  function stopFollowing() {
    pendingFocus.current = null
    jump.current = null
  }

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    stopFollowing()
    if (busy) return // the rows on screen belong to the filters before
    const row = (e.target as HTMLElement).closest<HTMLElement>('[data-index]')
    if (!row) return
    const index = Number(row.dataset.index)
    const line = rowAt(index)
    if (!line) return
    const editable = isEditable(line)
    if (e.code === 'Enter' && !e.ctrlKey && !e.altKey) {
      e.preventDefault()
      onOpen(line, true)
    } else if (e.code === 'Space' && !e.ctrlKey && !e.altKey) {
      e.preventDefault()
      onOpen(line, false)
    } else if (e.altKey && (e.code === 'ArrowDown' || e.code === 'ArrowUp')) {
      e.preventDefault()
      focusRow(index + (e.code === 'ArrowDown' ? 1 : -1))
    } else if (e.altKey && e.code === 'KeyR' && editable && (drafts[line.id] === undefined || drafts[line.id] === (line.translation ?? ''))) {
      e.preventDefault()
      void retranslate(line)
    } else if (e.altKey && e.code === 'KeyQ' && editable && line.qc_status !== 'clean' && (drafts[line.id] === undefined || drafts[line.id] === (line.translation ?? ''))) {
      e.preventDefault()
      if (!e.repeat) void autofix(line)
    }
  }

  if (failed && !loaded) return <div className="p-6"><NoticeBox tone="error">Could not load the lines.</NoticeBox></div>
  if (loaded && total === 0) return <p className="p-6 text-body text-muted">No lines match these filters.</p>
  return (
    <div className="flex h-full min-h-0 flex-1 flex-col" onKeyDown={onKeyDown}>
      {error && (
        <div className="border-b border-rule px-4 py-2"><NoticeBox tone="error">{error}</NoticeBox></div>
      )}
      {notice && (
        <p role="status" className="border-b border-rule px-4 py-2 text-body text-muted">
          {notice}
        </p>
      )}
      <div className="flex min-h-0 flex-1 flex-col overflow-x-auto">
        <div className="flex min-h-0 flex-1 flex-col">
          <div ref={scroller} onWheel={stopFollowing} onPointerDown={stopFollowing} onTouchStart={stopFollowing} aria-busy={busy || undefined} className={`min-h-0 flex-1 overflow-auto ${busy ? 'pointer-events-none opacity-55' : ''}`}>
            <div className="relative w-full" style={{ height: virtualizer.getTotalSize() }}>
              {items.map((item) => {
                const line = rowAt(item.index)
                const isActive = activeId != null && line?.id === activeId
                return (
                  <div
                    key={item.key}
                    data-index={item.index}
                    ref={(element) => {
                      virtualizer.measureElement(element)
                      if (element && line && pendingFocus.current?.index === item.index) {
                        element.querySelector<HTMLButtonElement>('button')?.focus()
                        pendingFocus.current = null
                      }
                    }}
                    aria-current={isActive ? 'true' : undefined}
                    onClick={() => line && onOpen(line, false)}
                    onDoubleClick={() => line && onOpen(line, true)}
                    className={`grid grid-cols-[56px_minmax(0,1fr)_minmax(0,1fr)_20px] gap-x-6 absolute left-0 top-0 w-full items-start border-l-[3px] ${isActive ? 'border-l-indigo-solid bg-indigo-tint' : 'border-l-transparent'} pl-[17px] pr-5 border-b border-rule py-4 max-[720px]:grid-cols-[minmax(0,1fr)_20px] max-[720px]:gap-x-3 max-[720px]:gap-y-1.5 max-[720px]:pl-[13px] max-[720px]:pr-4`}
                    style={{ transform: `translateY(${item.start}px)`, minHeight: ROW_HEIGHT }}
                  >
                    {line && <RowCells line={line} draft={drafts[line.id]} searching={searching} />}
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
