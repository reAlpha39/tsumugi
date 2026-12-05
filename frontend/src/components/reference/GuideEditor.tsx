import { useEffect, useLayoutEffect, useRef, useState, type JSX } from 'react'
import { primaryButton, secondaryButton } from '../common/buttons'
import { textarea } from '../settings/fieldStyles'
import { useReportDirty } from '../settings/useDirty'

const MAX_BOX_PX = 640

export interface GuideEditorProps {
  initial: string
  busy: boolean
  error: string | null
  onSave: (text: string) => void
  onCancel: () => void
  onDirtyChange: (dirty: boolean) => void
  onDraftChange?: (text: string) => void // the meter follows the draft
}

/** The whole guide in one text box. The draft is seeded once, so a re-read guide never resets it. */
export function GuideEditor({ initial, busy, error, onSave, onCancel, onDirtyChange, onDraftChange }: GuideEditorProps): JSX.Element {
  const [draft, setDraft] = useState(initial)
  const [seed] = useState(initial) // dirty is measured against what the box opened with, not the live prop
  const box = useRef<HTMLTextAreaElement>(null)
  useReportDirty(draft !== seed, onDirtyChange)
  useEffect(() => box.current?.focus(), [])
  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, MAX_BOX_PX)}px`
  }, [draft])

  return (
    <div>
      <textarea
        ref={box}
        aria-label="Style guide"
        className={`${textarea} max-h-[640px] resize-none overflow-y-auto whitespace-pre-wrap`}
        value={draft}
        onChange={(e) => {
          setDraft(e.target.value)
          onDraftChange?.(e.target.value)
        }}
      />
      <div className="mt-3 flex gap-2">
        <button type="button" disabled={busy} onClick={() => onSave(draft)} className={primaryButton}>Save</button>
        <button type="button" disabled={busy} onClick={onCancel} className={secondaryButton}>Cancel</button>
      </div>
      {error && <p role="alert" className="mt-2 text-body text-crimson">{error}</p>}
    </div>
  )
}
