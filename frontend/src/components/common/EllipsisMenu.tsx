import { Ellipsis } from 'lucide-react'
import { useEffect, useId, useRef, useState, type JSX, type KeyboardEvent, type ReactNode } from 'react'
import { secondaryButton } from './buttons'

export const MENU_ITEM = 'flex w-full items-center justify-between gap-4 rounded-control px-2.5 py-1.5 text-left text-body hover:bg-paper focus-visible:bg-paper focus-visible:outline-none disabled:opacity-60 disabled:hover:bg-transparent'

export interface EllipsisMenuProps {
  /** A choice inside the menu is on: the button is tinted, so it shows while the menu is closed. */
  active?: boolean
  disabled?: boolean
  className?: string
  /** The items. A `menuitem` closes the menu when picked; a `menuitemcheckbox` leaves it open. */
  children: ReactNode
}

/** The ⋯ button at the end of a page header's buttons, and its menu. */
export function EllipsisMenu({ active = false, disabled = false, className = '', children }: EllipsisMenuProps): JSX.Element {
  const [open, setOpen] = useState(false)
  const menuId = useId()
  const rootRef = useRef<HTMLDivElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const items = () => Array.from(menuRef.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]:not(:disabled)') ?? [])

  useEffect(() => {
    if (open) items()[0]?.focus()
  }, [open])
  useEffect(() => {
    if (!open) return
    const outside = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', outside)
    return () => document.removeEventListener('mousedown', outside)
  }, [open])

  const close = () => {
    setOpen(false)
    buttonRef.current?.focus()
  }
  const onKeyDown = (e: KeyboardEvent) => {
    if (!open) return
    if (e.key === 'Escape') {
      e.preventDefault()
      close()
    } else if (e.key === 'Tab') {
      setOpen(false)
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const list = items()
      const at = list.indexOf(document.activeElement as HTMLElement)
      list[(at + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length]?.focus()
    }
  }

  return (
    <div ref={rootRef} className="relative inline-flex" onKeyDown={onKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        aria-label={active ? 'More, options on' : 'More'}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        disabled={disabled}
        className={`${secondaryButton} px-2! ${active ? 'border-indigo-line! bg-indigo-tint! text-indigo!' : ''} ${className}`}
        onClick={() => setOpen(!open)}
      >
        <Ellipsis size={16} aria-hidden="true" />
      </button>
      {open && (
        <div
          id={menuId}
          ref={menuRef}
          role="menu"
          className="absolute right-0 top-full z-20 mt-1 flex min-w-60 flex-col rounded-card border border-rule bg-surface p-1"
          onClickCapture={(e) => {
            if ((e.target as Element).closest('[role="menuitem"]:not(:disabled)')) close()
          }}
        >
          {children}
        </div>
      )}
    </div>
  )
}
