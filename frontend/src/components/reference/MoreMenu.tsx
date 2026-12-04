import { Ellipsis } from 'lucide-react'
import { useEffect, useId, useRef, useState, type JSX, type KeyboardEvent } from 'react'
import { secondaryButton } from '../common/buttons'

const ITEM = 'flex w-full items-center justify-between gap-4 rounded-control px-2.5 py-1.5 text-left text-body hover:bg-paper focus-visible:bg-paper focus-visible:outline-none disabled:opacity-60 disabled:hover:bg-transparent'

export interface MoreMenuProps {
  declined: number
  rejectAll: number
  askDisabled: boolean
  rejectDisabled: boolean
  onAsk: () => void
  onReject: () => void
}

/** The ⋯ menu of the Reference header: the two actions that rarely apply. */
export function MoreMenu({ declined, rejectAll, askDisabled, rejectDisabled, onAsk, onReject }: MoreMenuProps): JSX.Element {
  const [open, setOpen] = useState(false)
  const menuId = useId()
  const rootRef = useRef<HTMLDivElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (open) menuRef.current?.querySelector<HTMLElement>('[role="menuitem"]:not(:disabled)')?.focus()
  }, [open])
  useEffect(() => {
    if (!open) return
    const outside = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', outside)
    return () => document.removeEventListener('mousedown', outside)
  }, [open])

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape' && open) {
      e.preventDefault()
      setOpen(false)
      buttonRef.current?.focus()
    } else if (e.key === 'Tab') {
      setOpen(false)
    }
  }
  const pick = (action: () => void) => () => {
    setOpen(false)
    buttonRef.current?.focus()
    action()
  }

  return (
    <div ref={rootRef} className="relative inline-flex" onKeyDown={onKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        aria-label="More"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        className={`${secondaryButton} px-2!`}
        onClick={() => setOpen(!open)}
      >
        <Ellipsis size={16} aria-hidden="true" />
      </button>
      {open && (
        <div id={menuId} ref={menuRef} role="menu" className="absolute right-0 top-full z-20 mt-1 flex min-w-60 flex-col rounded-card border border-rule bg-surface p-1">
          <button type="button" role="menuitem" disabled={askDisabled} className={ITEM} onClick={pick(onAsk)}>
            Ask declined terms again{' '}
            <span className="text-meta text-muted">{declined}</span>
          </button>
          <button type="button" role="menuitem" disabled={rejectDisabled} className={`${ITEM} text-crimson`} onClick={pick(onReject)}>
            Reject all waiting{' '}
            <span className="text-meta text-muted">{rejectAll > 0 ? rejectAll : ''}</span>
          </button>
        </div>
      )}
    </div>
  )
}
