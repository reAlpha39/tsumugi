import { Ellipsis } from 'lucide-react'
import { useEffect, useRef, useState, type JSX, type KeyboardEvent } from 'react'
import { Link } from 'react-router'
import type { ProjectOut } from '../../types'

// Room the popover needs below the button; if there is less, it opens above.
const MENU_HEIGHT = 120
const ITEM = 'block w-full rounded px-2.5 py-1.5 text-left text-body hover:bg-paper focus-visible:bg-indigo-tint focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-indigo'

interface RowMenuProps {
  project: ProjectOut
  canDelete: boolean
  onDelete: () => void
}

export function RowMenu({ project, canDelete, onDelete }: RowMenuProps): JSX.Element {
  const [open, setOpen] = useState(false)
  const [above, setAbove] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)

  const items = () => Array.from(menuRef.current?.querySelectorAll<HTMLElement>('[role="menuitem"]:not(:disabled)') ?? [])

  useEffect(() => {
    if (open) items()[0]?.focus()
  }, [open])
  useEffect(() => {
    if (!open) return
    function outside(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', outside)
    return () => document.removeEventListener('mousedown', outside)
  }, [open])

  function toggle() {
    if (!open) {
      const rect = buttonRef.current?.getBoundingClientRect()
      setAbove(!!rect && rect.bottom + MENU_HEIGHT > window.innerHeight)
    }
    setOpen(!open)
  }

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault()
      setOpen(false)
      buttonRef.current?.focus()
    } else if (e.key === 'Tab') {
      setOpen(false)
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const list = items()
      const at = list.indexOf(document.activeElement as HTMLElement)
      const step = e.key === 'ArrowDown' ? 1 : -1
      list[(at + step + list.length) % list.length]?.focus()
    }
  }

  const base = `/p/${project.id}`
  return (
    <div ref={rootRef} className="relative inline-block" onKeyDown={onKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        aria-label={`More for ${project.title}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={toggle}
        className="flex h-8 w-8 items-center justify-center rounded-control text-muted hover:bg-paper"
      >
        <Ellipsis size={16} aria-hidden="true" />
      </button>
      {open && (
        <div
          ref={menuRef}
          role="menu"
          className={`absolute right-0 z-10 min-w-44 rounded-control border border-rule bg-surface p-1 shadow-md ${above ? 'bottom-full mb-1' : 'top-full mt-1'}`}
        >
          <Link role="menuitem" to={`${base}/settings/game`} className={ITEM} onClick={() => setOpen(false)}>Settings</Link>
          <Link role="menuitem" to={`${base}/patch`} className={ITEM} onClick={() => setOpen(false)}>Patch</Link>
          <div role="separator" className="my-1 border-t border-rule" />
          <button
            type="button"
            role="menuitem"
            disabled={!canDelete}
            className={`${ITEM} text-crimson disabled:opacity-50`}
            onClick={() => { setOpen(false); buttonRef.current?.focus(); onDelete() }}
          >
            Delete project…
          </button>
        </div>
      )}
    </div>
  )
}
