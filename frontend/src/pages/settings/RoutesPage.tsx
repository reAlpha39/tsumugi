import { useEffect, useRef, useState, type JSX } from 'react'
import { flushSync } from 'react-dom'
import { useParams } from 'react-router'
import { ButtonSpinner } from '../../components/common/ButtonSpinner'
import { ConfirmDialog } from '../../components/common/ConfirmDialog'
import { primaryButton, secondaryButton } from '../../components/common/buttons'
import { detailMessage } from '../../components/common/errors'
import { showError } from '../../components/common/toast'
import { RouteEditor } from '../../components/routes/RouteEditor'
import { RouteList } from '../../components/routes/RouteList'
import { addRoute, deleteRoute, makeDraft, toRoutes } from '../../components/routes/routesDraft'
import { useProjectSave } from '../../components/settings/projectSave'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useReportDirty } from '../../components/settings/useDirty'
import { getFiles, getProject, suggestRoutes, updateProject } from '../../services/api'
import type { FileOut, StoryRoute } from '../../types'

const NO_TICKS: ReadonlySet<number> = new Set()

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
  const rowRef = useRef<HTMLButtonElement>(null)

  const busy = state.busy || suggesting
  const dirty = JSON.stringify(toRoutes(draft)) !== JSON.stringify(toRoutes(saved))
  useReportDirty(dirty, onDirtyChange)

  const select = (key: number | null) => {
    setSelected(key)
    setTicked(NO_TICKS)
  }

  const add = () => {
    if (busy) return
    const next = addRoute(draft)
    flushSync(() => {
      setDraft(next)
      select(next[next.length - 1].key)
    })
    nameRef.current?.focus()
  }

  const remove = () => {
    if (selected === null) return
    const at = draft.findIndex((route) => route.key === selected)
    const next = deleteRoute(draft, selected)
    flushSync(() => {
      setDraft(next)
      select((next[at] ?? next[at - 1])?.key ?? null)
    })
    rowRef.current?.focus()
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
    <SectionPage
      title="Routes"
      scroll={false}
      actions={
        <div className="flex flex-wrap gap-2">
          <button {...off(busy)} aria-busy={suggesting} className={secondaryButton} onClick={askOrSuggest}>
            <ButtonSpinner on={suggesting} />
            Suggest from script names
          </button>
          <button {...off(busy)} className={secondaryButton} onClick={add}>Add route</button>
        </div>
      }
    >
      {/* Side by side each part scrolls on its own; on a phone they stand in one column that scrolls as a whole,
          with room at the bottom for the editor's footer, which would cover the focused row.
          Inert while a request is out: its answer replaces the draft, and an edit made meanwhile would be lost. */}
      <div
        inert={busy}
        className="grid min-h-0 flex-1 grid-cols-[280px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] gap-3.5 max-[720px]:flex max-[720px]:flex-col max-[720px]:overflow-y-auto max-[720px]:scroll-pb-28"
      >
        <RouteList draft={draft} files={files} selected={selected} onSelect={select} selectedRef={rowRef} />
        <RouteEditor
          key={selected}
          draft={draft}
          files={files}
          selected={selected}
          ticked={ticked}
          onChange={setDraft}
          onTick={setTicked}
          onDelete={remove}
          onEmptied={() => rowRef.current?.focus()}
          nameRef={nameRef}
        />
      </div>
      <div className="flex items-center justify-end gap-2">
        {state.saved && !dirty && <span role="status" className="mr-1 text-muted">Saved</span>}
        <button {...off(!dirty || busy)} className={secondaryButton} onClick={discard}>Discard</button>
        <button {...off(!dirty || busy)} aria-busy={state.busy} className={primaryButton} onClick={() => void save()}>
          <ButtonSpinner on={state.busy} />
          Save
        </button>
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
    </SectionPage>
  )
}

/** Where the scripts are sorted into the routes of the story, which Route review reads in order. */
export function RoutesPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { setDirty } = useSettings()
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

  if (!data) return <SectionPage title="Routes" failed={failed}>{null}</SectionPage>
  return <RoutesForm slug={slug} routes={data.routes} files={data.files} onDirtyChange={setDirty} />
}
