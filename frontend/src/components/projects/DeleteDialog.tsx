import { useEffect, useRef, useState } from 'react'
import { ApiError, deleteProject } from '../../services/api'
import type { ProjectOut } from '../../types'
import { Card } from '../common/Card'
import { dangerButton, secondaryButton } from '../common/buttons'

export function DeleteDialog({ project, onCancel, onDeleted }: { project: ProjectOut; onCancel: () => void; onDeleted: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const cancelRef = useRef<HTMLButtonElement>(null)
  const deleteRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    cancelRef.current?.focus()
    return () => previous?.focus()
  }, [])
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape' && !busy) { e.preventDefault(); onCancel() }
      if (e.key === 'Tab' && busy) e.preventDefault()
      else if (e.key === 'Tab') {
        if (e.shiftKey && document.activeElement === cancelRef.current) { e.preventDefault(); deleteRef.current?.focus() }
        else if (!e.shiftKey && document.activeElement === deleteRef.current) { e.preventDefault(); cancelRef.current?.focus() }
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [busy, onCancel])

  async function remove() {
    if (busy) return
    setBusy(true)
    setError('')
    try { await deleteProject(project.id); onDeleted() }
    catch (e) { setError(e instanceof ApiError ? e.detail ?? 'Could not delete project.' : 'Could not delete project.') }
    finally { setBusy(false) }
  }

  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-paper/70 p-4">
    <Card role="alertdialog" aria-modal="true" aria-labelledby="delete-project-heading" className="flex w-full max-w-md flex-col gap-3 p-5">
      <h2 id="delete-project-heading" className="text-section font-semibold">Delete {project.title}?</h2>
      <p>This will permanently delete the project workspace, including its translations and history. The game folder and any installed patch will be left untouched.</p>
      {error && <p role="alert" className="text-crimson">{error}</p>}
      <div className="mt-2 flex justify-end gap-2">
        <button ref={cancelRef} type="button" className={secondaryButton} disabled={busy} onClick={onCancel}>Cancel</button>
        <button ref={deleteRef} type="button" className={dangerButton} disabled={busy} onClick={() => void remove()}>{busy ? 'Deleting…' : 'Delete project'}</button>
      </div>
    </Card>
  </div>
}
