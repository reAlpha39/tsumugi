import { useEffect, useRef, useState, type JSX } from 'react'

const BTN = 'rounded-control border px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'

/** Delete, or the `label` given, asks once: the first click turns it into Confirm delete beside Cancel. The parent keys it by the item. */
export function ConfirmDelete({ label = 'Delete', onConfirm, disabled }: { label?: string; onConfirm: () => void; disabled?: boolean }): JSX.Element {
  const [asking, setAsking] = useState(false)
  const deleteRef = useRef<HTMLButtonElement>(null)
  const confirmRef = useRef<HTMLButtonElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const refocus = useRef(false) // the reset came from inside: put focus back on Delete
  const reset = () => {
    const active = document.activeElement
    refocus.current = active === confirmRef.current || active === cancelRef.current
    setAsking(false)
  }
  useEffect(() => {
    if (asking) confirmRef.current?.focus()
    else if (refocus.current) deleteRef.current?.focus()
    refocus.current = false
  }, [asking])
  useEffect(() => {
    if (!asking) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && reset()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [asking])
  if (!asking) return <button ref={deleteRef} type="button" disabled={disabled} onClick={() => setAsking(true)} className={`${BTN} border-rule`}>{label}</button>
  return (
    <>
      <button ref={confirmRef} type="button" disabled={disabled} onClick={onConfirm} className={`${BTN} border-crimson text-crimson`}>Confirm delete</button>
      <button ref={cancelRef} type="button" onClick={reset} className={`${BTN} border-rule`}>Cancel</button>
    </>
  )
}
