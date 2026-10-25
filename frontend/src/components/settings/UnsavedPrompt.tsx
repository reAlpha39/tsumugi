import { useEffect, useRef, type JSX } from 'react'
import { Card } from '../common/Card'
import { dangerButton, secondaryButton } from '../common/buttons'

export function UnsavedPrompt({
  onStay,
  onDiscard,
}: {
  onStay: () => void
  onDiscard: () => void
}): JSX.Element {
  const stayRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    stayRef.current?.focus()
  }, [])

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        onStay()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onStay])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-paper/70 p-4">
      <Card
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="unsaved-prompt-heading"
        className="flex w-full max-w-md flex-col gap-3 p-5"
      >
        <h3 id="unsaved-prompt-heading" className="text-section font-semibold">
          Discard unsaved changes?
        </h3>
        <p className="text-body text-ink">Your edits on this page have not been saved.</p>
        <div className="mt-2 flex justify-end gap-2">
          <button ref={stayRef} type="button" autoFocus className={secondaryButton} onClick={onStay}>
            Stay
          </button>
          <button type="button" className={dangerButton} onClick={onDiscard}>
            Discard
          </button>
        </div>
      </Card>
    </div>
  )
}
