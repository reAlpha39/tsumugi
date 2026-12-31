import { X } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ReactNode, type RefObject } from 'react'
import { BusyButton } from './BusyButton'
import { dangerButton, primaryButton, secondaryButton } from './buttons'
import { Card } from './Card'

export interface DialogQuestion {
  text: string
  confirmLabel: string
  onConfirm: () => void
  onDismiss: () => void
  /** Focused once the question is dismissed. */
  returnFocus: RefObject<HTMLElement | null>
}

export interface FormDialogProps {
  heading: ReactNode
  dirty: boolean
  busy: boolean
  saveLabel: string
  saveDisabled?: boolean
  /** Nothing is left to cancel: the save button stands alone. */
  noCancel?: boolean
  onSave: () => void
  onClose: () => void
  onDirtyChange?: (dirty: boolean) => void
  /** Focused on open. */
  initialFocus: RefObject<HTMLElement | null>
  /** Left end of the footer, hidden while a question shows. */
  footerStart?: ReactNode
  /** At most 480px wide instead of 640px. */
  narrow?: boolean
  /** Between the body and the footer, outside what scrolls. */
  strip?: ReactNode
  question?: DialogQuestion | null
  children: ReactNode
}

const FOCUSABLE = 'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled)'
const ASK = 'flex flex-1 flex-wrap items-center gap-2 rounded-control border px-2 py-1.5'

/** A modal form: focus trap, Escape and backdrop close, and a question before edits are lost. */
export function FormDialog({ heading, dirty, busy, saveLabel, saveDisabled, noCancel = false, onSave, onClose, onDirtyChange, initialFocus, footerStart, narrow = false, strip, question, children }: FormDialogProps) {
  const [discarding, setDiscarding] = useState(false)
  const headingId = useId()
  const dialogRef = useRef<HTMLDivElement>(null)
  const keepRef = useRef<HTMLButtonElement>(null)
  const askFrom = useRef<HTMLElement | null>(null)
  const lastQuestion = useRef(question)
  const ask = discarding ? 'discard' : question ? 'question' : null
  const prevAsk = useRef<typeof ask>(null)
  const wasBusy = useRef(false)
  const dirtyCallback = useRef(onDirtyChange)

  // Focus starts in the first field and returns to the opener on close.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null
    initialFocus.current?.focus()
    return () => opener?.focus()
  }, [initialFocus])

  useEffect(() => { dirtyCallback.current = onDirtyChange })
  useEffect(() => { dirtyCallback.current?.(dirty) }, [dirty])
  useEffect(() => () => dirtyCallback.current?.(false), [])

  useEffect(() => { if (question) lastQuestion.current = question })

  // A question takes focus; leaving it puts focus back where it was.
  useEffect(() => {
    if (ask) keepRef.current?.focus()
    else if (prevAsk.current === 'question') lastQuestion.current?.returnFocus.current?.focus()
    else if (prevAsk.current) (askFrom.current?.isConnected ? askFrom.current : initialFocus.current)?.focus()
    prevAsk.current = ask
  }, [ask, initialFocus])

  // A disabled control drops focus, so when a request ends focus goes back inside.
  useEffect(() => {
    if (wasBusy.current && !busy && !dialogRef.current?.contains(document.activeElement)) dialogRef.current?.querySelector<HTMLElement>('[data-save]')?.focus()
    wasBusy.current = busy
  }, [busy])

  function requestClose() {
    if (busy || discarding) return
    if (!dirty) { onClose(); return }
    askFrom.current = document.activeElement as HTMLElement | null
    question?.onDismiss()
    setDiscarding(true)
  }

  function discard() {
    setDiscarding(false)
    onDirtyChange?.(false)
    onClose()
  }

  useEffect(() => {
    function key(e: KeyboardEvent) {
      // The leave-page prompt owns Escape and Tab while it shows; Escape during IME composition belongs to the IME.
      // Safari can send the Escape that cancels a kana conversion with isComposing false and keyCode 229.
      if (e.isComposing || e.keyCode === 229 || document.querySelector('[role="alertdialog"]')) return
      if (e.key === 'Escape') {
        e.preventDefault()
        if (busy) return
        if (discarding) setDiscarding(false)
        else if (question) question.onDismiss()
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

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-paper/70 p-4 max-[720px]:p-0"
      onMouseDown={(e) => { if (e.target === e.currentTarget) requestClose() }}
    >
      <Card
        role="dialog"
        aria-modal="true"
        aria-labelledby={headingId}
        className={`flex max-h-[calc(100dvh-2rem)] w-full ${narrow ? 'max-w-120' : 'max-w-160'} flex-col max-[720px]:h-full max-[720px]:max-h-none max-[720px]:max-w-none max-[720px]:rounded-none max-[720px]:border-0`}
      >
        <div ref={dialogRef} className="flex min-h-0 flex-1 flex-col">
          <header className="flex items-center gap-2 border-b border-rule px-5 pb-3 pt-4">
            <h2 id={headingId} className="min-w-0 flex-1 truncate text-pane font-semibold">{heading}</h2>
            <button type="button" aria-label="Close" disabled={busy} onClick={requestClose} className="inline-flex size-8 items-center justify-center rounded-control text-muted hover:bg-paper hover:text-ink disabled:opacity-50">
              <X size={16} aria-hidden="true" />
            </button>
          </header>
          <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-auto px-5 py-4">
            {children}
          </div>
          {strip && <div className="border-t border-rule px-5 py-2">{strip}</div>}
          <footer className="flex items-center gap-2 border-t border-rule px-5 pb-4 pt-3">
            {ask === 'discard' && (
              <div role="alert" className={`${ASK} border-need-line bg-ochre-tint text-ochre-ink`}>
                <span className="flex-1">Discard changes?</span>
                <button ref={keepRef} type="button" className={secondaryButton} onClick={() => setDiscarding(false)}>Keep editing</button>
                <button type="button" className={dangerButton} onClick={discard}>Discard</button>
              </div>
            )}
            {ask === 'question' && question && (
              <div role="alert" className={`${ASK} border-danger-line bg-crimson-tint text-crimson`}>
                <span className="flex-1">{question.text}</span>
                <button ref={keepRef} type="button" className={secondaryButton} disabled={busy} onClick={question.onDismiss}>Cancel</button>
                <BusyButton className={dangerButton} disabled={busy} onClick={question.onConfirm}>{question.confirmLabel}</BusyButton>
              </div>
            )}
            {ask === null && (
              <>
                {footerStart}
                <span className="flex-1" />
                {!noCancel && <button type="button" className={secondaryButton} disabled={busy} onClick={requestClose}>Cancel</button>}
                <BusyButton data-save className={primaryButton} disabled={busy || saveDisabled} onClick={onSave}>{saveLabel}</BusyButton>
              </>
            )}
          </footer>
        </div>
      </Card>
    </div>
  )
}
