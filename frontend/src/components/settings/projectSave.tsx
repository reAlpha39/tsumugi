import { useState } from 'react'
import { ButtonSpinner } from '../common/ButtonSpinner'
import { NoticeBox } from '../common/NoticeBox'
import { primaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import type { ProjectOut } from '../../types'
import { showError, showSuccess } from '../common/toast'

/** Saves a piece of the project. `save` reports the saved project, and a toast says how it went; `fail` shows a reason the page itself found, inline. */
// oxlint-disable-next-line react/only-export-components
export function useProjectSave() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  // The server's last refusal, so a section can mark the setting it names; it also shows as a toast.
  const [refused, setRefused] = useState<string | null>(null)

  const save = async (send: () => Promise<ProjectOut>): Promise<ProjectOut | null> => {
    setBusy(true)
    setError(null)
    setRefused(null)
    setSaved(false)
    try {
      const project = await send()
      setSaved(true)
      showSuccess('Saved.')
      return project
    } catch (err) {
      const message = detailMessage(err, 'Could not save.')
      setRefused(message)
      showError(message)
      return null
    } finally {
      setBusy(false)
    }
  }
  const fail = (message: string) => {
    setError(message)
    setSaved(false)
  }
  return { busy, error, refused, saved, save, fail }
}

export interface SaveRowProps {
  label: string
  state: ReturnType<typeof useProjectSave>
  onSave: () => void
  /** What the save still needs, e.g. a re-import: it stays beside the button after a save. */
  note?: string | null
  disabled?: boolean
}

export function SaveRow({ label, state, onSave, note, disabled = false }: SaveRowProps) {
  return (
    <div className="mt-2">
      <div className="flex items-center gap-3">
        <button type="button" className={primaryButton} disabled={state.busy || disabled} aria-busy={state.busy} onClick={onSave}>
          <ButtonSpinner on={state.busy} />
          {label}
        </button>
        {state.saved && note && <span role="status" className="text-muted">{note}</span>}
      </div>
      {state.error && <NoticeBox tone="error" className="mt-2">{state.error}</NoticeBox>}
    </div>
  )
}
