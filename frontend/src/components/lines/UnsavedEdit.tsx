/** Under the English box while it holds text that is not saved. */
export function UnsavedEdit({ onDiscard, disabled = false }: { onDiscard: () => void; disabled?: boolean }) {
  return (
    <p className="-mt-0.5 text-meta text-ochre-ink">
      Unsaved edit, kept if you open another line.{' '}
      <button type="button" disabled={disabled} onClick={onDiscard} className="text-indigo hover:underline disabled:opacity-50">Discard edit</button>
    </p>
  )
}
