import { useEffect, useId, useRef, useState, type JSX } from 'react'
import { flushSync } from 'react-dom'
import { Link } from 'react-router'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { Card } from '../common/Card'
import { ConfirmDialog } from '../common/ConfirmDialog'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { NoticeBox } from '../common/NoticeBox'
import { showError, showWarning } from '../common/toast'
import { WaitBars } from '../common/WaitBars'
import { RouteChart } from '../routes/RouteChart'
import { RouteEditor } from '../routes/RouteEditor'
import { addRoute, deleteRoute, makeDraft, nearest, setReadFirst, toReasons, toRoutes, type DraftRoute, type Reason } from '../routes/routesDraft'
import { routeLabel } from '../routes/routeText'
import { useOrderCheck } from '../routes/useOrderCheck'
import { useWidth } from '../routes/useWidth'
import { LiveTime, StatePill } from '../run/RunState'
import { useProjectSave } from '../settings/projectSave'
import { useReportDirty } from '../settings/useDirty'
import { getFiles, getProject, suggestRoutes, updateProject } from '../../services/api'
import type { FileOut, OrderCheck, StoryRoute } from '../../types'
import { PageHead } from './PageHead'
import type { TabProps } from './referenceUrl'

const NO_TICKS: ReadonlySet<number> = new Set()
const TITLE = 'Routes'

const PANEL = 340
const GAP = 14
/** The chart card's padding and border, both sides. */
const CHART_EDGE = 42
/** From this width of the tab on, the panel stands beside the chart. */
const SIDE_BY_SIDE = 1000
/** Below this width the flowchart becomes a tree with one route a row. */
const FLOWCHART = 640

/** What the last check added and to which routes, and what it named but could not show. */
const checkText = (draft: DraftRoute[], reasons: Reason[], unproven: OrderCheck['unproven']): string => {
  const names = draft.filter((route) => reasons.some(({ key }) => key === route.key)).map(routeLabel)
  const texts = [
    reasons.length > 0 && `${reasons.length} ${reasons.length === 1 ? 'link' : 'links'} added: ${names.join(', ')}`,
    unproven.length > 0 && `Not proven: ${unproven.map(({ route, reads }) => `${route} after ${reads}`).join(', ')}`,
  ].filter(Boolean)
  return texts.join('. ') || 'Nothing missing'
}

interface RoutesData { routes: StoryRoute[]; files: FileOut[] }

const NOTHING_YET: RoutesData = { routes: [], files: [] }

function RoutesForm({ slug, data, onChanged, onDirtyChange }: {
  slug: string
  /** Null until it is read: the page stands locked, with bars where the routes will be. */
  data: RoutesData | null
  onChanged: () => void
  onDirtyChange: (dirty: boolean) => void
}): JSX.Element {
  const isLoading = data === null
  const { routes, files } = data ?? NOTHING_YET
  const [saved, setSaved] = useState(() => makeDraft(routes, files))
  const [draft, setDraft] = useState(saved)
  const [selected, setSelected] = useState<number | null>(saved[0]?.key ?? null) // a route's key; null is "Not in a route"
  const [ticked, setTicked] = useState(NO_TICKS)
  const [asking, setAsking] = useState(false)
  const [suggesting, setSuggesting] = useState(false)
  const [withHScenes, setWithHScenes] = useState(false)
  const hScenesNote = useId()
  const orderCheck = useOrderCheck(slug)
  const [reasons, setReasons] = useState<Reason[] | null>(null) // of the last check; null before one
  const [unproven, setUnproven] = useState<OrderCheck['unproven']>([])
  const state = useProjectSave()
  const nameRef = useRef<HTMLInputElement>(null)
  const cardRef = useRef<HTMLButtonElement>(null)
  const checkRef = useRef<HTMLButtonElement>(null)
  const [sizeRef, measured] = useWidth()
  const width = measured || SIDE_BY_SIDE
  const isBeside = width >= SIDE_BY_SIDE

  const [wasLoading, setWasLoading] = useState(isLoading)
  if (wasLoading && !isLoading) {
    const next = makeDraft(routes, files)
    setWasLoading(false)
    setSaved(next)
    setDraft(next)
    setSelected(next[0]?.key ?? null)
  }

  const isChecking = orderCheck.begun !== null
  // Locks the routes while a request is out: its answer replaces the draft, and an edit made meanwhile would be lost.
  const busy = isLoading || state.busy || suggesting || isChecking
  const dirty = JSON.stringify(toRoutes(draft)) !== JSON.stringify(toRoutes(saved))
  useReportDirty(dirty, onDirtyChange)

  const select = (key: number | null) => {
    setSelected(key)
    setTicked(NO_TICKS)
  }

  const add = (after: number | null) => {
    if (busy) return
    const next = addRoute(draft, after)
    flushSync(() => {
      setDraft(next)
      select(next[next.length - 1].key)
    })
    nameRef.current?.focus()
  }

  const remove = () => {
    if (selected === null) return
    const next = deleteRoute(draft, selected)
    flushSync(() => {
      setDraft(next)
      select(nearest(draft, selected).at(-1) ?? next[0]?.key ?? null)
    })
    cardRef.current?.focus()
  }

  const discard = () => {
    if (!dirty || busy) return
    setDraft(saved)
    setReasons(null)
    select(selected === null || saved.some((route) => route.key === selected) ? selected : saved[0]?.key ?? null)
  }

  const save = async () => {
    if (!dirty || busy) return
    const out = await state.save(() => updateProject(slug, { routes: toRoutes(draft) }))
    if (!out) return
    // The same routes in the same order, so each keeps its key and the selected one stays selected.
    const next = makeDraft(out.routes, files, draft.map((route) => route.key))
    setSaved(next)
    setDraft(next)
    setReasons(null)
    onChanged()
  }

  const suggest = async () => {
    setAsking(false)
    setSuggesting(true)
    try {
      const next = makeDraft((await suggestRoutes(slug, withHScenes)).routes, files)
      if (next.length === 0) {
        showWarning('No routes found in the scripts.')
        return
      }
      setDraft(next)
      setReasons(null)
      select(next[0].key)
    } catch (err) {
      showError(detailMessage(err, 'Could not group the scripts.'))
    } finally {
      setSuggesting(false)
    }
  }

  const check = async () => {
    if (busy || draft.length < 2) return
    setReasons(null)
    try {
      const answer = await orderCheck.run(toRoutes(draft))
      if (!answer) return
      if (answer.error) {
        showError(answer.error)
        return
      }
      const found = toReasons(draft, answer.links)
      setDraft(found.reduce((routes, { key, other }) => setReadFirst(routes, key, other, true), draft))
      setReasons(found)
      setUnproven(answer.unproven)
      if (found.length > 0) select(found[0].key)
    } catch (err) {
      showError(detailMessage(err, 'Could not link the routes.'))
    }
  }

  const stopCheck = () => {
    orderCheck.stop()
    checkRef.current?.focus()
  }

  const askOrSuggest = () => {
    if (busy) return
    if (draft.length > 0) setAsking(true)
    else void suggest()
  }

  // `aria-disabled`, not `disabled`: the button just used would drop the keyboard focus.
  const off = (isOff: boolean) => ({ type: 'button' as const, 'aria-disabled': isOff || undefined })

  const tools = (
    <>
      <label className="flex items-center gap-2 text-meta text-muted">
        <input
          type="checkbox"
          className="accent-indigo-solid"
          checked={withHScenes}
          aria-describedby={withHScenes ? hScenesNote : undefined}
          onChange={(event) => setWithHScenes(event.target.checked)}
        />
        Include explicit scripts
      </label>
      <button {...off(busy)} aria-busy={suggesting} className={secondaryButton} onClick={askOrSuggest}>
        <ButtonSpinner on={suggesting} />
        Group scripts
      </button>
      {/* One button for both, so the focus stays on it. */}
      <button
        {...off(!isChecking && (busy || draft.length < 2))}
        ref={checkRef}
        className={`${isChecking ? dangerButton : secondaryButton} min-w-[92px]`}
        onKeyDown={(event) => { if (event.repeat && event.key === 'Enter') event.preventDefault() }} // held, it would start and stop over and over
        onClick={(event) => {
          if (event.detail > 1) return // the second click of a double-click would stop the check
          if (isChecking) stopCheck()
          else void check()
        }}
      >
        {isChecking ? 'Stop' : 'Link routes'}
      </button>
    </>
  )

  return (
    <>
      <PageHead
        title={TITLE}
        actions={
          <>
            <button {...off(!dirty || busy)} className={secondaryButton} onClick={discard}>Discard</button>
            <button {...off(!dirty || busy)} aria-busy={state.busy} className={primaryButton} onClick={() => void save()}>
              <ButtonSpinner on={state.busy} />
              Save
            </button>
          </>
        }
      >
        <span role="status" className="min-w-0 wrap-anywhere text-muted">
          {isChecking ? <StatePill look={{ word: 'Linking', tone: 'indigo' }} /> : reasons && checkText(draft, reasons, unproven)}
        </span>
        {/* Outside the status, or a screen reader would read out every second. */}
        {orderCheck.begun && <LiveTime begun={orderCheck.begun} className="text-muted" />}
      </PageHead>
      {withHScenes && (
        <div id={hScenesNote} className="shrink-0">
          <NoticeBox onPage action={<Link to={`/p/${slug}/settings/runners`} className={secondaryButton}>Runners</Link>}>
            Read-through and Link routes will send these scripts to the runner in full. The provider may block them or disable the account. With the content guard on, they stay out.
          </NoticeBox>
        </div>
      )}
      {/* Each part scrolls on its own; on a phone they stand in one column that scrolls as a whole,
          with room at the top for the scripts' heading, which would cover the focused row. */}
      <div
        ref={sizeRef}
        aria-busy={isLoading}
        className="flex min-h-0 flex-1 max-[720px]:overflow-y-auto max-[720px]:scroll-pt-13"
        style={{ flexDirection: isBeside ? 'row' : 'column', gap: GAP }}
      >
        <RouteChart
          draft={draft}
          files={files}
          selected={selected}
          onSelect={select}
          onAdd={add}
          selectedRef={cardRef}
          tools={tools}
          isLocked={busy}
          width={width - CHART_EDGE - (isBeside ? PANEL + GAP : 0)}
          isTree={width < FLOWCHART}
          isLoading={isLoading}
          className={isBeside ? 'flex-1' : 'max-h-1/2 shrink-0 max-[720px]:max-h-none'}
        />
        {isLoading ? (
          <Card className={`min-h-0 min-w-0 p-4 ${isBeside ? 'shrink-0' : 'flex-1 max-[720px]:flex-none'}`} style={{ width: isBeside ? PANEL : undefined }}>
            <WaitBars rows={5} />
          </Card>
        ) : (
          <RouteEditor
            key={selected}
            slug={slug}
            draft={draft}
            files={files}
            selected={selected}
            ticked={ticked}
            onChange={setDraft}
            onTick={setTicked}
            onDelete={remove}
            reasons={reasons ?? undefined}
            onEmptied={() => cardRef.current?.focus()}
            nameRef={nameRef}
            width={isBeside ? PANEL : undefined}
            isLocked={busy}
          />
        )}
      </div>
      {asking && (
        <ConfirmDialog
          heading="Replace the routes?"
          stayLabel="Cancel"
          confirmLabel="Replace"
          onStay={() => setAsking(false)}
          onConfirm={() => void suggest()}
        />
      )}
    </>
  )
}

/** Where the scripts are sorted into the routes of the story, which Route review reads in order.
 *  It loads once: a reload on the page's polls would throw away unsaved edits. */
export function RoutesTab({ slug, onChanged, onDirtyChange }: Omit<TabProps, 'reloadKey'>): JSX.Element {
  const [data, setData] = useState<RoutesData | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let current = true
    Promise.all([getProject(slug), getFiles(slug)]).then(
      ([{ routes }, files]) => {
        if (current) setData({ routes, files })
      },
      () => {
        if (current) setFailed(true)
      },
    )
    return () => {
      current = false
    }
  }, [slug])

  if (!failed) return <RoutesForm slug={slug} data={data} onChanged={onChanged} onDirtyChange={onDirtyChange} />
  return (
    <>
      <PageHead title={TITLE} />
      <NoticeBox tone="error">Could not load the routes.</NoticeBox>
    </>
  )
}
