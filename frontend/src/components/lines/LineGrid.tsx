import { useVirtualizer } from '@tanstack/react-virtual'
import { Circle, CircleCheck, Diamond, Flag, Hexagon, MessageSquareText, OctagonAlert, Square, Triangle, TriangleAlert, type LucideIcon } from 'lucide-react'
import { useEffect, useImperativeHandle, useRef, useState, type KeyboardEvent, type Ref } from 'react'
import { flushSync } from 'react-dom'
import { useShellRefresh } from '../../context'
import { ApiError, approveLine, autofixLine, editLine, retranslateLine } from '../../services/api'
import type { LineOut, LineStatus } from '../../types'
import { useAssistantChanges } from '../assistant/assistantContext'
import { primaryButton, secondaryButton } from '../common/buttons'
import { MaskedText } from '../common/MaskedText'
import { Pill, type PillTone } from '../common/Pill'
import { autofixKeptMessage, type AutofixNote } from './autofixMessage'
import { useLinePages, type LineFilters } from './useLinePages'

const ROW_HEIGHT = 64
// Below these container widths a row stacks into one column. Tailwind needs the full class strings, so they stay literal here;
// e2e/layout.spec.ts probes the same widths (compact 790, full 920).
const LAYOUT = {
  full: {
    columns: 'grid grid-cols-[120px_120px_minmax(200px,1fr)_minmax(200px,1fr)_170px] gap-x-4 @max-[920px]:grid-cols-1',
    hideHeader: '@max-[920px]:hidden',
    speakerLine: '@max-[920px]:flex @max-[920px]:items-center @max-[920px]:gap-2',
    englishStack: '@max-[920px]:flex @max-[920px]:flex-col @max-[920px]:items-start @max-[920px]:gap-1',
    stateCell: 'col-start-5 row-start-1 @max-[920px]:col-auto @max-[920px]:row-auto',
    approve: 'col-start-5 row-start-2 @max-[920px]:col-auto @max-[920px]:row-auto',
    tall: 'row-span-2 @max-[920px]:row-auto',
  },
  compact: {
    columns: 'grid grid-cols-[120px_minmax(200px,1fr)_minmax(200px,1fr)_170px] gap-x-4 @max-[790px]:grid-cols-1',
    hideHeader: '@max-[790px]:hidden',
    speakerLine: '@max-[790px]:flex @max-[790px]:items-center @max-[790px]:gap-2',
    englishStack: '@max-[790px]:flex @max-[790px]:flex-col @max-[790px]:items-start @max-[790px]:gap-1',
    stateCell: 'col-start-4 row-start-1 @max-[790px]:col-auto @max-[790px]:row-auto',
    approve: 'col-start-4 row-start-2 @max-[790px]:col-auto @max-[790px]:row-auto',
    tall: 'row-span-2 @max-[790px]:row-auto',
  },
} as const

const STATUS: Record<LineStatus, { label: string; Icon: LucideIcon; tone: PillTone }> = {
  untranslated: { label: 'Untranslated', Icon: Circle, tone: 'neutral' },
  drafted: { label: 'Drafted', Icon: Triangle, tone: 'indigo' },
  accepted: { label: 'Accepted', Icon: Square, tone: 'indigo' },
  reviewed: { label: 'Edited', Icon: Diamond, tone: 'indigo' },
  approved: { label: 'Approved', Icon: CircleCheck, tone: 'moss' },
  orphaned: { label: 'Orphaned', Icon: Hexagon, tone: 'neutral' },
}

function Mark({ Icon, label, color }: { Icon: LucideIcon; label: string; color: string }) {
  return (
    <span role="img" aria-label={label} title={label} className={color}>
      <Icon aria-hidden="true" className="size-4" />
    </span>
  )
}

function StateCell({ line, className }: { line: LineOut; className: string }) {
  const { label, Icon, tone } = STATUS[line.status]
  const issues = line.qc_issues.map((issue) => issue.message).join('\n')
  const flags = line.flags.map((flag) => flag.note).join('\n')
  return (
    <div className={`flex flex-wrap items-center gap-1.5 ${className}`}>
      <Pill tone={tone} icon={Icon}>{label}</Pill>
      {line.qc_status === 'warning' && <Mark Icon={TriangleAlert} label={`QC warning: ${issues}`} color="text-ochre-ink" />}
      {line.qc_status === 'error' && <Mark Icon={OctagonAlert} label={`QC error: ${issues}`} color="text-crimson" />}
      {line.flags.length > 0 && <Mark Icon={Flag} label={`Flagged: ${flags}`} color="text-ochre-ink" />}
      {line.note && <Mark Icon={MessageSquareText} label={`Agent note: ${line.note}`} color="text-muted" />}
    </div>
  )
}

interface RowCellsProps {
  line: LineOut
  active?: boolean
  compact?: boolean
  onSave: (line: LineOut, text: string) => void
  onApprove: (line: LineOut, text: string) => void
  onDiscard: (line: LineOut) => void
}

function RowCells({ line, active, compact, onSave, onApprove, onDiscard }: RowCellsProps) {
  const value = line.translation ?? ''
  const [draft, setDraft] = useState(value)
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    // a save, an agent or Alt+R changed the stored translation; show it
    setSeen(value)
    setDraft(value)
  }
  const layout = compact ? LAYOUT.compact : LAYOUT.full
  const orphaned = line.status === 'orphaned'
  // A row scrolled out of the window unmounts without a blur, so the unsaved text is saved on the way out.
  const latest = useRef({ line, draft, onSave })
  useEffect(() => {
    latest.current = { line, draft, onSave }
  })
  useEffect(
    () => () => {
      const { line: last, draft: text, onSave: save } = latest.current
      if (last.status !== 'orphaned' && text !== (last.translation ?? '')) save(last, text)
    },
    [],
  )
  return (
    <>
      {!compact && (
        <div className="min-w-0">
          <p className="text-body">{orphaned ? 'Orphaned' : line.ordinal}</p>
          <p title={line.file_path} className="truncate text-meta text-muted">
            {line.file_path}
          </p>
        </div>
      )}
      <div className={`contents ${layout.speakerLine}`}>
        <p className="truncate text-body">{line.speaker_raw}</p>
        <StateCell line={line} className={layout.stateCell} />
      </div>
      <p lang="ja" className={`whitespace-pre-wrap text-jp ${layout.tall}`}>
        <MaskedText text={line.source} />
      </p>
      <div className={`contents ${layout.englishStack}`}>
      {orphaned ? (
        <div className={`flex flex-col items-start gap-1 ${layout.tall}`}>
          {line.translation !== null && (
            <>
              <p className="whitespace-pre-wrap text-body text-muted">
                <MaskedText text={line.translation} />
              </p>
              <button type="button" className={primaryButton} onClick={() => onDiscard(line)}>
                Discard translation
              </button>
            </>
          )}
        </div>
      ) : (
        <textarea
          aria-label={`English, line ${line.ordinal}`}
          value={draft}
          onChange={(e) => {
            latest.current.draft = e.target.value
            setDraft(e.target.value)
          }}
          onBlur={(e) => onSave(line, e.currentTarget.value)}
          rows={2}
          className={`field-sizing-content min-h-[52px] w-full resize-none rounded-control border bg-input p-2 text-body ${layout.tall} ${
            active ? 'border-indigo-line' : 'border-rule'
          }`}
        />
      )}
      {line.status !== 'orphaned' && line.status !== 'approved' && line.translation !== null && line.qc_status !== 'error' && (
        <button type="button" className={`${secondaryButton} h-6 px-2 text-meta justify-self-start ${layout.approve}`} onClick={() => onApprove(line, draft)}>
          Approve
        </button>
      )}
      </div>
    </>
  )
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
  compact?: boolean
  onActivate?: (line: LineOut) => void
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

/** Every line of the project in a virtualised grid, with inline edit and approve. */
export function LineGrid({ slug, filters, activeId, compact, onActivate, onLineChange, updatedLine, scrollTarget, ref, onAutofixingChange, initialRect }: LineGridProps) {
  const refreshRail = useShellRefresh()
  const { total, loaded, failed, rowAt, ensure, replace, refetch } = useLinePages(slug, filters)
  useAssistantChanges(refetch)
  const replaceLine = (line: LineOut) => {
    replace(line)
    onLineChange?.(line)
  }

  useEffect(() => {
    if (updatedLine) replace(updatedLine)
  }, [updatedLine, replace])
  const { columns, hideHeader } = compact ? LAYOUT.compact : LAYOUT.full
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null) // a kept auto-fix: said quietly, it is not a failure
  // A kept note is about the line it came from, so it goes when another line becomes the active one.
  const [noticeFor, setNoticeFor] = useState(activeId)
  if (noticeFor !== activeId) {
    setNoticeFor(activeId)
    setNotice(null)
  }
  const scroller = useRef<HTMLDivElement>(null)
  // The edit in flight per line: a blur that follows Ctrl+Enter or an Approve click waits for it instead of saving twice.
  const saving = useRef(new Map<number, { text: string; done: Promise<LineOut> }>())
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
  const items = virtualizer.getVirtualItems()
  const first = items[0]?.index ?? 0
  const last = items.length ? items[items.length - 1].index : -1
  useEffect(() => {
    if (last >= first) void ensure(first, last)
  }, [ensure, first, last])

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

  /** Save the text if it differs from the stored translation; resolves to the line as it now stands. */
  function commit(line: LineOut, text: string): Promise<LineOut> {
    const flight = saving.current.get(line.id)
    if (flight?.text === text) return flight.done
    if (!flight && text === (line.translation ?? '')) return Promise.resolve(line)
    const done: Promise<LineOut> = (flight ? flight.done.catch(() => undefined) : Promise.resolve())
      .then(() => editLine(slug, line.id, text))
      .then((updated) => {
        flushSync(() => replaceLine(updated)) // the row must show the saved text before the blur that may follow compares against it
        refreshRail()
        return updated
      })
      .finally(() => {
        if (saving.current.get(line.id)?.done === done) saving.current.delete(line.id)
      })
    saving.current.set(line.id, { text, done })
    return done
  }

  async function run(failure: string, action: () => Promise<boolean | void>): Promise<boolean> {
    setError(null)
    setNotice(null)
    try {
      return (await action()) !== false
    } catch (err) {
      setError(failureMessage(failure, err))
      return false
    }
  }

  const save = (line: LineOut, text: string) => run('Could not save the translation.', async () => void (await commit(line, text)))

  const saveAndApprove = (line: LineOut, text: string) =>
    run('Could not approve the line.', async () => {
      const current = await commit(line, text)
      if (current.translation === null) return false // nothing to approve
      if (current.qc_status === 'error') {
        // An approved line with QC errors would ship as the original Japanese, so it is not approved.
        const issues = current.qc_issues.map((issue) => issue.message).join('; ')
        setError(`Line ${current.ordinal} has QC errors, so it was not approved: ${issues}`)
        return false
      }
      if (current.status !== 'approved') {
        replaceLine(await approveLine(slug, line.id))
        refreshRail()
      }
    })

  const discard = (line: LineOut) =>
    run('Could not discard the translation.', async () => {
      replaceLine(await editLine(slug, line.id, ''))
      refreshRail()
    })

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

  function focusRow(index: number) {
    if (index < 0 || index >= total) return
    virtualizer.scrollToIndex(index)
    const find = () => scroller.current?.querySelector<HTMLTextAreaElement>(`[data-index="${index}"] textarea`)
    const box = find()
    if (box) box.focus()
    else requestAnimationFrame(() => find()?.focus()) // the row is scrolled into view first
  }

  function stopFollowing() {
    jump.current = null
  }

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    stopFollowing()
    const row = (e.target as HTMLElement).closest<HTMLElement>('[data-index]')
    if (!row) return
    const index = Number(row.dataset.index)
    const line = rowAt(index)
    if (!line) return
    const text = row.querySelector('textarea')?.value ?? line.translation ?? ''
    if (e.code === 'Enter' && e.ctrlKey && line.status !== 'orphaned') {
      e.preventDefault()
      void saveAndApprove(line, text).then((ok) => ok && focusRow(index + 1))
    } else if (e.altKey && (e.code === 'ArrowDown' || e.code === 'ArrowUp')) {
      e.preventDefault()
      focusRow(index + (e.code === 'ArrowDown' ? 1 : -1))
    } else if (e.altKey && e.code === 'KeyR' && line.status !== 'orphaned') {
      e.preventDefault()
      void retranslate(line)
    } else if (e.altKey && e.code === 'KeyQ' && line.status !== 'orphaned' && line.qc_status !== 'clean') {
      e.preventDefault()
      if (!e.repeat) void autofix(line)
    }
  }

  if (failed && !loaded) return <p className="p-6 text-body text-crimson">Could not load the lines.</p>
  if (loaded && total === 0) return <p className="p-6 text-body text-muted">No lines match these filters.</p>
  return (
    <div className="flex h-full min-h-0 flex-1 flex-col" onKeyDown={onKeyDown}>
      {error && (
        <p role="alert" className="border-b border-rule px-4 py-2 text-body text-crimson">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="border-b border-rule px-4 py-2 text-body text-muted">
          {notice}
        </p>
      )}
      <div className="flex min-h-0 flex-1 flex-col overflow-x-auto">
        <div className="flex min-h-0 flex-1 flex-col">
          <div className={`${columns} ${hideHeader} border-l-[3px] border-l-transparent pl-[13px] pr-4 border-b border-rule h-9 items-center text-meta font-medium text-muted`}>
            {!compact && <span>Line</span>}
            <span>Speaker</span>
            <span>Japanese</span>
            <span>English</span>
            <span>State</span>
          </div>
          <div ref={scroller} onWheel={stopFollowing} onPointerDown={stopFollowing} onTouchStart={stopFollowing} className="min-h-0 flex-1 overflow-auto">
            <div className="relative w-full" style={{ height: virtualizer.getTotalSize() }}>
              {items.map((item) => {
                const line = rowAt(item.index)
                const isActive = activeId != null && line?.id === activeId
                return (
                  <div
                    key={item.key}
                    data-index={item.index}
                    ref={virtualizer.measureElement}
                    aria-current={isActive ? 'true' : undefined}
                    onFocusCapture={() => {
                      if (line) onActivate?.(line)
                    }}
                    onClick={() => {
                      if (line) onActivate?.(line)
                    }}
                    className={`${columns} absolute left-0 top-0 w-full items-start border-l-[3px] ${
                      isActive ? 'border-l-indigo-solid bg-indigo-tint' : 'border-l-transparent'
                    } pl-[13px] pr-4 border-b border-rule py-2`}
                    style={{ transform: `translateY(${item.start}px)`, minHeight: ROW_HEIGHT }}
                  >
                    {line && (
                      <RowCells
                        key={line.id}
                        line={line}
                        active={isActive}
                        compact={compact}
                        onSave={save}
                        onApprove={saveAndApprove}
                        onDiscard={discard}
                      />
                    )}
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
