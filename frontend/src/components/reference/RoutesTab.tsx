import { useEffect, useRef, useState, type JSX } from 'react'
import { flushSync } from 'react-dom'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { ConfirmDialog } from '../common/ConfirmDialog'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { NoticeBox } from '../common/NoticeBox'
import { showError } from '../common/toast'
import { RouteChart } from '../routes/RouteChart'
import { RouteEditor } from '../routes/RouteEditor'
import { addRoute, deleteRoute, makeDraft, nearest, toRoutes } from '../routes/routesDraft'
import { useWidth } from '../routes/useWidth'
import { useProjectSave } from '../settings/projectSave'
import { useReportDirty } from '../settings/useDirty'
import { getFiles, getProject, suggestRoutes, updateProject } from '../../services/api'
import type { FileOut, StoryRoute } from '../../types'
import type { TabProps } from './referenceUrl'

const NO_TICKS: ReadonlySet<number> = new Set()

const PANEL = 340
const GAP = 14
/** The chart card's padding and border, both sides. */
const CHART_EDGE = 42
/** From this width of the tab on, the panel stands beside the chart. */
const SIDE_BY_SIDE = 1000
/** Below this width the flowchart becomes a tree with one route a row. */
const FLOWCHART = 640

function RoutesForm({ slug, routes, files, onDirtyChange }: {
  slug: string
  routes: StoryRoute[]
  files: FileOut[]
  onDirtyChange: (dirty: boolean) => void
}): JSX.Element {
  const [saved, setSaved] = useState(() => makeDraft(routes, files))
  const [draft, setDraft] = useState(saved)
  const [selected, setSelected] = useState<number | null>(saved[0]?.key ?? null) // a route's key; null is "Not in a route"
  const [ticked, setTicked] = useState(NO_TICKS)
  const [asking, setAsking] = useState(false)
  const [suggesting, setSuggesting] = useState(false)
  const state = useProjectSave()
  const nameRef = useRef<HTMLInputElement>(null)
  const cardRef = useRef<HTMLButtonElement>(null)
  const [sizeRef, measured] = useWidth()
  const width = measured || SIDE_BY_SIDE
  const isBeside = width >= SIDE_BY_SIDE

  const busy = state.busy || suggesting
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
  }

  const suggest = async () => {
    setAsking(false)
    setSuggesting(true)
    try {
      const next = makeDraft((await suggestRoutes(slug)).routes, files)
      if (next.length === 0) {
        showError('The script names suggest no routes.')
        return
      }
      setDraft(next)
      select(next[0].key)
    } catch (err) {
      showError(detailMessage(err, 'Could not suggest routes.'))
    } finally {
      setSuggesting(false)
    }
  }

  const askOrSuggest = () => {
    if (busy) return
    if (draft.length > 0) setAsking(true)
    else void suggest()
  }

  // `aria-disabled`, not `disabled`: the button just used would drop the keyboard focus.
  const off = (isOff: boolean) => ({ type: 'button' as const, 'aria-disabled': isOff || undefined })

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3.5">
      <div className="flex flex-wrap items-center gap-2">
        <button {...off(busy)} aria-busy={suggesting} className={secondaryButton} onClick={askOrSuggest}>
          <ButtonSpinner on={suggesting} />
          Suggest from script names
        </button>
        <div className="ml-auto flex items-center gap-2">
          {state.saved && !dirty && <span role="status" className="mr-1 text-muted">Saved</span>}
          <button {...off(!dirty || busy)} className={secondaryButton} onClick={discard}>Discard</button>
          <button {...off(!dirty || busy)} aria-busy={state.busy} className={primaryButton} onClick={() => void save()}>
            <ButtonSpinner on={state.busy} />
            Save
          </button>
        </div>
      </div>
      {/* Each part scrolls on its own; on a phone they stand in one column that scrolls as a whole,
          with room at the bottom for the editor's footer, which would cover the focused row.
          Inert while a request is out: its answer replaces the draft, and an edit made meanwhile would be lost. */}
      <div
        ref={sizeRef}
        inert={busy}
        className="flex min-h-0 flex-1 max-[720px]:overflow-y-auto max-[720px]:scroll-pb-28"
        style={{ flexDirection: isBeside ? 'row' : 'column', gap: GAP }}
      >
        <RouteChart
          draft={draft}
          files={files}
          selected={selected}
          onSelect={select}
          onAdd={add}
          selectedRef={cardRef}
          width={width - CHART_EDGE - (isBeside ? PANEL + GAP : 0)}
          isTree={width < FLOWCHART}
          className={isBeside ? 'flex-1' : 'max-h-1/2 shrink-0 max-[720px]:max-h-none'}
        />
        <RouteEditor
          key={selected}
          draft={draft}
          files={files}
          selected={selected}
          ticked={ticked}
          onChange={setDraft}
          onTick={setTicked}
          onDelete={remove}
          onEmptied={() => cardRef.current?.focus()}
          nameRef={nameRef}
          width={isBeside ? PANEL : undefined}
        />
      </div>
      {asking && (
        <ConfirmDialog
          heading="Replace the routes with a suggestion?"
          stayLabel="Cancel"
          confirmLabel="Replace"
          onStay={() => setAsking(false)}
          onConfirm={() => void suggest()}
        />
      )}
    </div>
  )
}

/** Where the scripts are sorted into the routes of the story, which Route review reads in order.
 *  It loads once: a reload on the page's polls would throw away unsaved edits. */
export function RoutesTab({ slug, onDirtyChange }: Pick<TabProps, 'slug' | 'onDirtyChange'>): JSX.Element | null {
  const [data, setData] = useState<{ routes: StoryRoute[]; files: FileOut[] } | null>(null)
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

  if (failed) return <NoticeBox tone="error">Could not load the routes.</NoticeBox>
  return data && <RoutesForm slug={slug} routes={data.routes} files={data.files} onDirtyChange={onDirtyChange} />
}
