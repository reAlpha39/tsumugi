import type { JSX } from 'react'
import { ConfirmDialog } from '../common/ConfirmDialog'

export function UnsavedPrompt({
  onStay,
  onDiscard,
}: {
  onStay: () => void
  onDiscard: () => void
}): JSX.Element {
  return (
    <ConfirmDialog
      heading="Discard unsaved changes?"
      stayLabel="Stay"
      confirmLabel="Discard"
      onStay={onStay}
      onConfirm={onDiscard}
    >
      <p className="text-body text-ink">Your edits on this page have not been saved.</p>
    </ConfirmDialog>
  )
}
