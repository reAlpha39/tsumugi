import { useEffect, useState, type JSX } from 'react'

const BTN = 'rounded-control border px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'

/** Delete asks once: the first click turns it into Confirm delete beside Cancel. The parent keys it by the item. */
export function ConfirmDelete({ onConfirm, disabled }: { onConfirm: () => void; disabled?: boolean }): JSX.Element {
  const [asking, setAsking] = useState(false)
  useEffect(() => {
    if (!asking) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setAsking(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [asking])
  if (!asking) return <button type="button" disabled={disabled} onClick={() => setAsking(true)} className={`${BTN} border-rule`}>Delete</button>
  return (
    <>
      <button type="button" disabled={disabled} onClick={onConfirm} className={`${BTN} border-crimson text-crimson`}>Confirm delete</button>
      <button type="button" onClick={() => setAsking(false)} className={`${BTN} border-rule`}>Cancel</button>
    </>
  )
}
