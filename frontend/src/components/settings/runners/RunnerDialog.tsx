import { useEffect, useRef, useState } from 'react'
import type { RunnerView } from '../../../types'
import { dangerButton } from '../../common/buttons'
import { detailMessage } from '../../common/errors'
import { FormDialog } from '../../common/FormDialog'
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

/** One runner's editor: it saves, removes and clears the key of that runner alone. */
export function RunnerDialog({ saved, otherNames, usedBy, onSave, onRemove, onClearKey, onClose, onDirtyChange }: RunnerDialogProps) {
  const [savedView, setSavedView] = useState(saved)
  const [start, setStart] = useState(() => (saved ? draftOf(saved) : newDraft()))
  const [draft, setDraft] = useState(start)
  const [errors, setErrors] = useState<Partial<Record<DraftField, string>>>({})
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const busyRef = useRef(false)
  const fieldsRef = useRef<HTMLDivElement>(null)
  const nameRef = useRef<HTMLInputElement>(null)
  const removeRef = useRef<HTMLButtonElement>(null)

  const dirty = !sameDraft(draft, start)
  const heading = savedView ? savedView.name : 'Add runner'

  useEffect(() => {
    if (Object.keys(errors).length > 0) fieldsRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [errors])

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
    else setAsking(false)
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
    <FormDialog
      heading={heading}
      dirty={dirty}
      busy={busy}
      saveLabel={savedView ? 'Save' : 'Add runner'}
      onSave={save}
      onClose={onClose}
      onDirtyChange={onDirtyChange}
      initialFocus={nameRef}
      footerStart={savedView && <button ref={removeRef} type="button" className={dangerButton} disabled={busy} onClick={() => setAsking(true)}>Remove runner</button>}
      question={asking ? { text: `Remove ${savedView?.name ?? ''}?${usedText}`, confirmLabel: 'Remove', onConfirm: remove, onDismiss: () => setAsking(false), returnFocus: removeRef } : null}
    >
      <div ref={fieldsRef} className="contents">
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
    </FormDialog>
  )
}
