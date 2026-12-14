import { X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { RunnerView } from '../../../types'
import { BusyButton } from '../../common/BusyButton'
import { dangerButton, primaryButton, secondaryButton } from '../../common/buttons'
import { Card } from '../../common/Card'
import { detailMessage } from '../../common/errors'
import { RunnerFormFields } from './RunnerFormFields'
import { draftOf, newDraft, sameDraft, validateDraft, withKind, type DraftField, type RunnerDraft } from './runnerForm'

export type SaveOutcome = 'saved' | 'failed' | { keyError: string; saved: RunnerView }

export interface RunnerDialogProps {
  /** The runner being edited; null adds a new one. */
  saved: RunnerView | null
  otherNames: string[]
  usedBy: string[]
  onSave: (draft: RunnerDraft) => Promise<SaveOutcome>
  onRemove: () => Promise<boolean>
  onClearKey: () => Promise<void>
  onClose: () => void
  onDirtyChange?: (dirty: boolean) => void
}

const FOCUSABLE = 'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled)'
const ASK = 'flex flex-1 flex-wrap items-center gap-2 rounded-control border px-2 py-1.5'

/** One runner's editor: it saves, removes and clears the key of that runner alone. */
export function RunnerDialog({ saved, otherNames, usedBy, onSave, onRemove, onClearKey, onClose, onDirtyChange }: RunnerDialogProps) {
  const [savedView, setSavedView] = useState(saved)
  const [start, setStart] = useState(() => (saved ? draftOf(saved) : newDraft()))
  const [draft, setDraft] = useState(start)
  const [errors, setErrors] = useState<Partial<Record<DraftField, string>>>({})
  const [ask, setAsk] = useState<'discard' | 'remove' | null>(null)
  const [busy, setBusy] = useState(false)
  const busyRef = useRef(false)
  const dialogRef = useRef<HTMLDivElement>(null)
  const nameRef = useRef<HTMLInputElement>(null)
  const keepRef = useRef<HTMLButtonElement>(null)
  const removeRef = useRef<HTMLButtonElement>(null)
  const askFrom = useRef<HTMLElement | null>(null)
  const prevAsk = useRef<typeof ask>(null)
  const wasBusy = useRef(false)
  const dirtyCallback = useRef(onDirtyChange)

  const dirty = !sameDraft(draft, start)
  const heading = savedView ? savedView.name : 'Add runner'

  // Focus starts in Name and returns to the opener on close.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null
    nameRef.current?.focus()
    return () => opener?.focus()
  }, [])

  useEffect(() => { dirtyCallback.current = onDirtyChange })
  useEffect(() => { dirtyCallback.current?.(dirty) }, [dirty])
  useEffect(() => () => dirtyCallback.current?.(false), [])

  useEffect(() => {
    if (Object.keys(errors).length > 0) dialogRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [errors])

  // A question takes focus; leaving it puts focus back where it was.
  useEffect(() => {
    if (ask) keepRef.current?.focus()
    else if (prevAsk.current === 'remove') removeRef.current?.focus()
    else if (prevAsk.current) (askFrom.current?.isConnected ? askFrom.current : nameRef.current)?.focus()
    prevAsk.current = ask
  }, [ask])

  // A disabled control drops focus, so when a request ends focus goes back inside.
  useEffect(() => {
    if (wasBusy.current && !busy && !dialogRef.current?.contains(document.activeElement)) dialogRef.current?.querySelector<HTMLElement>('[data-save]')?.focus()
    wasBusy.current = busy
  }, [busy])

  function requestClose() {
    if (busy || ask === 'discard') return
    if (!dirty) { onClose(); return }
    askFrom.current = document.activeElement as HTMLElement | null
    setAsk('discard')
  }

  function discard() {
    setDraft(start)
    setAsk(null)
    onClose()
  }

  useEffect(() => {
    function key(e: KeyboardEvent) {
      // The leave-page prompt owns Escape and Tab while it shows; Escape during IME composition belongs to the IME.
      if (e.isComposing || document.querySelector('[role="alertdialog"]')) return
      if (e.key === 'Escape') {
        e.preventDefault()
        if (busy) return
        if (ask) setAsk(null)
        else requestClose()
        return
      }
      if (e.key !== 'Tab') return
      const items = [...(dialogRef.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])]
      if (items.length === 0) { e.preventDefault(); return }
      const first = items[0]
      const last = items[items.length - 1]
      const active = document.activeElement
      const outside = !dialogRef.current?.contains(active)
      if (e.shiftKey && (outside || active === first)) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && (outside || active === last)) { e.preventDefault(); first.focus() }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })

  const change = (patch: Partial<RunnerDraft>) => setDraft((d) => ({ ...d, ...patch }))

  async function run<T>(work: () => Promise<T>): Promise<T | undefined> {
    if (busyRef.current) return undefined
    busyRef.current = true
    setBusy(true)
    try { return await work() }
    catch { return undefined } // the caller reports its own failures; a throw counts as one
    finally { busyRef.current = false; setBusy(false) }
  }

  async function save() {
    const found = validateDraft(draft, otherNames)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const outcome = await run(() => onSave(draft))
    if (outcome === 'saved') { onClose(); return }
    if (!outcome || outcome === 'failed') return
    // The runner is saved but its key was not: the saved runner is the new baseline and the key field opens again.
    const next = draftOf(outcome.saved)
    setSavedView(outcome.saved)
    setStart(next)
    setDraft({ ...next, replacing: true, keyError: outcome.keyError })
  }

  async function remove() {
    const removed = await run(onRemove)
    if (removed) onClose()
    else setAsk(null)
  }

  async function clearKey() {
    await run(async () => {
      try {
        await onClearKey()
        setSavedView((view) => view && { ...view, has_key: false })
        change({ replacing: false, key: '', keyError: null })
      } catch (err) {
        change({ keyError: detailMessage(err, 'Could not clear the key.') })
      }
    })
  }

  const usedText = usedBy.length > 0 ? ` Used by ${usedBy.join(', ')}.` : ''

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-paper/70 p-4 max-[720px]:p-0"
      onMouseDown={(e) => { if (e.target === e.currentTarget) requestClose() }}
    >
      <Card
        role="dialog"
        aria-modal="true"
        aria-labelledby="runner-dialog-heading"
        className="flex max-h-[calc(100dvh-2rem)] w-full max-w-160 flex-col max-[720px]:h-full max-[720px]:max-h-none max-[720px]:max-w-none max-[720px]:rounded-none max-[720px]:border-0"
      >
        <div ref={dialogRef} className="flex min-h-0 flex-1 flex-col">
          <header className="flex items-center gap-2 border-b border-rule px-5 pb-3 pt-4">
            <h2 id="runner-dialog-heading" className="min-w-0 flex-1 truncate text-pane font-semibold">{heading}</h2>
            <button type="button" aria-label="Close" disabled={busy} onClick={requestClose} className="inline-flex size-8 items-center justify-center rounded-control text-muted hover:bg-paper hover:text-ink disabled:opacity-50">
              <X size={16} aria-hidden="true" />
            </button>
          </header>
          <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-auto px-5 py-4">
            <RunnerFormFields
              draft={draft}
              errors={errors}
              saved={savedView}
              busy={busy}
              usedBy={usedBy}
              nameRef={nameRef}
              onChange={change}
              onKind={(type) => setDraft((d) => withKind(d, type))}
              onClearKey={clearKey}
            />
          </div>
          <footer className="flex items-center gap-2 border-t border-rule px-5 pb-4 pt-3">
            {ask === 'discard' && (
              <div role="alert" className={`${ASK} border-need-line bg-ochre-tint text-ochre-ink`}>
                <span className="flex-1">Discard changes?</span>
                <button ref={keepRef} type="button" className={secondaryButton} onClick={() => setAsk(null)}>Keep editing</button>
                <button type="button" className={dangerButton} onClick={discard}>Discard</button>
              </div>
            )}
            {ask === 'remove' && (
              <div role="alert" className={`${ASK} border-danger-line bg-crimson-tint text-crimson`}>
                <span className="flex-1">{`Remove ${savedView?.name ?? ''}?${usedText}`}</span>
                <button ref={keepRef} type="button" className={secondaryButton} disabled={busy} onClick={() => setAsk(null)}>Cancel</button>
                <BusyButton className={dangerButton} disabled={busy} onClick={remove}>Remove</BusyButton>
              </div>
            )}
            {ask === null && (
              <>
                {savedView && <button ref={removeRef} type="button" className={dangerButton} disabled={busy} onClick={() => setAsk('remove')}>Remove runner</button>}
                <span className="flex-1" />
                <button type="button" className={secondaryButton} disabled={busy} onClick={requestClose}>Cancel</button>
                <BusyButton data-save className={primaryButton} disabled={busy} onClick={save}>{savedView ? 'Save' : 'Add runner'}</BusyButton>
              </>
            )}
          </footer>
        </div>
      </Card>
    </div>
  )
}
