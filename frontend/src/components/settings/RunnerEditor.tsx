import { useEffect, useRef, useState } from 'react'
import { deleteRunnerKey, putRunnerKey, putRunners } from '../../services/api'
import type { RunnerView } from '../../types'
import { secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { usePageSize } from '../common/usePageSize'
import { showError } from '../common/toast'
import { RunnerDialog, type SaveOutcome } from './runners/RunnerDialog'
import type { SortDir } from '../common/SortHeading'
import { draftOf, runnerNaturalDir, sameDraft, sortRunners, toUpdate, usedBy, viewToUpdate, type RunnerDraft, type RunnerSortKey } from './runners/runnerForm'
import { RunnerTable } from './runners/RunnerTable'

const FLASH_MS = 1200

interface RunnerEditorProps {
  runners: RunnerView[]
  /** The runners as the server saved them. */
  onSaved: (runners: RunnerView[]) => void
  /** The project's stage slots, so a runner can say which stages use it. */
  stageRunners: Record<string, string>
  onDirtyChange?: (dirty: boolean) => void
}

/** The runners as a table; each is edited in a popup that saves that runner alone. */
export function RunnerEditor({ runners, onSaved, stageRunners, onDirtyChange }: RunnerEditorProps) {
  const [size, setSize] = usePageSize('tsumugi.runners.pageSize')
  const [page, setPage] = useState(1)
  const [sort, setSort] = useState<RunnerSortKey>('saved')
  const [dir, setDir] = useState<SortDir>('asc')
  /** `name` is null while a new runner is added; it follows the runner once it is saved without its key. */
  const [popup, setPopup] = useState<{ name: string | null } | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const busyRef = useRef(false)
  const addRef = useRef<HTMLButtonElement>(null)
  const wasOpen = useRef(false)
  const flashTimer = useRef<ReturnType<typeof setTimeout>>(undefined)

  useEffect(() => () => clearTimeout(flashTimer.current), [])

  // When the opener row is gone (the runner was removed or renamed) focus would fall to the page: the Add button takes it.
  useEffect(() => {
    if (popup) { wasOpen.current = true; return }
    if (!wasOpen.current) return
    wasOpen.current = false
    if (!document.activeElement || document.activeElement === document.body) addRef.current?.focus()
  }, [popup])

  const saved = popup?.name != null ? runners.find((r) => r.name === popup.name) ?? null : null

  /** Clicking the sorted heading flips it; another starts in its natural direction. Either goes back to page 1. */
  function sortBy(key: RunnerSortKey) {
    setDir(key === sort ? (dir === 'asc' ? 'desc' : 'asc') : runnerNaturalDir(key))
    setSort(key)
    setPage(1)
  }

  const sorted = sortRunners(runners, sort, dir, stageRunners)

  function flashRow(name: string) {
    setFlash(name)
    clearTimeout(flashTimer.current)
    flashTimer.current = setTimeout(() => setFlash(null), FLASH_MS)
  }

  /** Runs one request at a time; a second call while one is in flight sends nothing. */
  async function exclusive<T>(work: () => Promise<T>, busy: T): Promise<T> {
    if (busyRef.current) return busy
    busyRef.current = true
    try { return await work() }
    finally { busyRef.current = false }
  }

  const save = (draft: RunnerDraft): Promise<SaveOutcome> => exclusive<SaveOutcome>(async () => {
    const index = saved ? runners.findIndex((r) => r.name === saved.name) : runners.length
    const key = draft.type === 'api' ? draft.key : ''
    // Right after a failed key the runner is saved already, so a second Save sends the key alone.
    const changed = !saved || !sameDraft({ ...draft, key: '' }, draftOf(saved))
    let views = runners
    if (changed) {
      const next = runners.map(viewToUpdate)
      if (saved) next[index] = toUpdate(draft, saved)
      else next.push(toUpdate(draft, null))
      try {
        views = await putRunners(next)
      } catch (err) {
        showError(detailMessage(err, 'Could not save the runner.'))
        return 'failed'
      }
    }
    let view = views[index]
    // Saved now, so show its row even if its key fails.
    setPage(Math.floor(sortRunners(views, sort, dir, stageRunners).findIndex((v) => v.name === view.name) / size) + 1)
    let keyError: string | null = null
    if (key !== '') {
      try {
        await putRunnerKey(view.name, key)
        view = { ...view, has_key: true }
      } catch (err) {
        keyError = `Key not saved: ${detailMessage(err, 'Could not save the key.')}`
      }
    }
    onSaved(views.map((v, i) => (i === index ? view : v)))
    if (keyError !== null) {
      setPopup({ name: view.name })
      return { keyError, saved: view }
    }
    setPopup(null)
    flashRow(view.name)
    return 'saved'
  }, 'failed')

  const remove = (): Promise<boolean> => exclusive(async () => {
    if (!saved) return false
    try {
      const views = await putRunners(runners.filter((r) => r.name !== saved.name).map(viewToUpdate))
      onSaved(views)
      setPage((p) => Math.min(p, Math.max(1, Math.ceil(views.length / size))))
      setPopup(null)
      return true
    } catch (err) {
      showError(detailMessage(err, 'Could not remove the runner.'))
      return false
    }
  }, false)

  const clearKey = (): Promise<void> => exclusive(async () => {
    if (!saved) return
    await deleteRunnerKey(saved.name) // a failure reaches the popup, which says so beside the key field
    onSaved(runners.map((r) => (r.name === saved.name ? { ...r, has_key: false } : r)))
  }, undefined)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="text-pane font-semibold">Runners</h3>
        <span className="text-meta text-muted">{runners.length}</span>
        <button
          ref={addRef}
          type="button"
          className={`${secondaryButton} ml-auto`}
          onClick={(e) => { e.currentTarget.focus(); setPopup({ name: null }) }}
        >
          Add runner
        </button>
      </div>

      <RunnerTable
        runners={sorted}
        stageRunners={stageRunners}
        flash={flash}
        sort={sort}
        dir={dir}
        onSort={sortBy}
        page={page}
        size={size}
        onPage={setPage}
        onSize={(next) => { setSize(next); setPage(1) }}
        onEdit={(name, opener) => { opener.focus(); setPopup({ name }) }}
      />

      <p className="text-muted">Changing a runner's endpoint or kind, or removing it, deletes its stored key.</p>

      {popup && (
        <RunnerDialog
          saved={saved}
          otherNames={runners.filter((r) => r.name !== popup.name).map((r) => r.name)}
          usedBy={popup.name ? usedBy(popup.name, stageRunners) : []}
          onSave={save}
          onRemove={remove}
          onClearKey={clearKey}
          onClose={() => setPopup(null)}
          onDirtyChange={onDirtyChange}
        />
      )}
    </div>
  )
}
