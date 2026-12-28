import { useEffect, useId, useRef, type JSX, type ReactNode } from 'react'
import { Card } from './Card'
import { dangerButton, secondaryButton } from './buttons'

export interface ConfirmDialogProps {
  heading: string
  children?: ReactNode
  /** The button that changes nothing; it has the focus first, and Escape does the same. */
  stayLabel: string
  confirmLabel: string
  onStay: () => void
  onConfirm: () => void
}

/** A question in the middle of the page that has to be answered before anything else. */
export function ConfirmDialog({ heading, children, stayLabel, confirmLabel, onStay, onConfirm }: ConfirmDialogProps): JSX.Element {
  const headingId = useId()
  const stayRef = useRef<HTMLButtonElement>(null)
  const confirmRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null
    stayRef.current?.focus()
    return () => opener?.focus()
  }, [])

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault()
        e.stopPropagation()
        onStay()
      } else if (e.key === 'Tab') {
        // Two buttons, so forward and back both go to the other one.
        e.preventDefault()
        const other = document.activeElement === stayRef.current ? confirmRef : stayRef
        other.current?.focus()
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
        aria-labelledby={headingId}
        className="flex w-full max-w-md flex-col gap-3 p-5"
      >
        <h3 id={headingId} className="text-pane font-semibold">
          {heading}
        </h3>
        {children}
        <div className="mt-2 flex justify-end gap-2">
          <button ref={stayRef} type="button" className={secondaryButton} onClick={onStay}>
            {stayLabel}
          </button>
          <button ref={confirmRef} type="button" className={dangerButton} onClick={onConfirm}>
            {confirmLabel}
          </button>
        </div>
      </Card>
    </div>
  )
}
