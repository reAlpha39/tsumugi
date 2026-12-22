import { FolderOpen, Menu, MessageSquare, Settings, type LucideIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { NavLink } from 'react-router'
import { AgyUsage } from './AgyUsage'
import { ThemeSwitch } from './ThemeSwitch'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  count?: number
}

const rowClass = ({ isActive }: { isActive: boolean }) =>
  `flex h-10 items-center gap-3 rounded-control px-3 text-body ${isActive ? 'bg-indigo-tint font-medium text-indigo' : 'text-ink hover:bg-paper'}`

interface NavDrawerProps {
  slug: string
  title: string
  items: NavItem[]
  /** Shown when the assistant can be opened; it toggles the assistant panel. */
  assistant: { open: boolean; toggle: () => void } | null
}

/** On a phone (up to 720px): a 48px top bar whose menu button opens the project navigation as a modal drawer. */
export function NavDrawer({ slug, title, items, assistant }: NavDrawerProps) {
  const [open, setOpen] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (open && !dialog.current?.open) dialog.current?.showModal()
  }, [open])
  const close = () => dialog.current?.close() // the dialog's close event clears `open`
  // The assistant covers the whole page on a phone, so going to a page closes it too.
  const leave = () => {
    if (assistant?.open) assistant.toggle()
    close()
  }

  return (
    <>
    <header className="hidden h-12 shrink-0 items-center justify-between gap-3 border-b border-rule bg-surface px-4 max-[720px]:flex">
      <span className="min-w-0 truncate text-pane font-semibold">{title}</span>
      <button type="button" aria-label="Open navigation" onClick={() => setOpen(true)} className="rounded-control p-1.5 text-muted hover:text-ink">
        <Menu size={20} aria-hidden="true" />
      </button>
    </header>
    {open && (
      <dialog
        ref={dialog}
        aria-label="Project navigation"
        onClose={() => setOpen(false)}
        onClick={(e) => { if (e.target === e.currentTarget) close() }} // a tap on the backdrop
        onKeyDown={(e) => { if (e.key === 'Escape') e.stopPropagation() }} // Esc closes the drawer, not the page's open card
        className="m-0 h-full max-h-none w-[280px] max-w-[85vw] border-r border-rule bg-surface p-0 text-ink backdrop:bg-black/40"
      >
        <div className="flex h-full flex-col">
          <p className="truncate px-4 py-4 text-pane font-semibold">{title}</p>
          <nav aria-label="Project pages" className="flex flex-col gap-0.5 px-2">
            {items.map(({ to, label, icon: Icon, count }) => (
              <NavLink key={to} to={to} onClick={leave} className={rowClass}>
                <Icon size={16} aria-hidden="true" />
                <span className="flex-1">{label}</span>
                {count && count > 0 ? (
                  <span className="min-w-5 rounded-full bg-ochre-tint px-1.5 text-center text-meta font-semibold text-ochre-ink">{count}</span>
                ) : null}
              </NavLink>
            ))}
            {assistant && (
              <button type="button" aria-pressed={assistant.open} onClick={() => { assistant.toggle(); close() }} className={`${rowClass({ isActive: assistant.open })} w-full text-left`}>
                <MessageSquare size={16} aria-hidden="true" />
                <span className="flex-1">Assistant</span>
              </button>
            )}
          </nav>
          <div className="mt-auto flex flex-col gap-0.5 border-t border-rule px-2 py-2">
            <AgyUsage />
            <NavLink to={`/p/${slug}/settings`} onClick={leave} className={rowClass}>
              <Settings size={16} aria-hidden="true" />
              <span>Settings</span>
            </NavLink>
            <NavLink to="/" end onClick={leave} className={rowClass}>
              <FolderOpen size={16} aria-hidden="true" />
              <span>All projects</span>
            </NavLink>
            <ThemeSwitch />
          </div>
        </div>
      </dialog>
    )}
    </>
  )
}
