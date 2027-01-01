import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { flushSync } from 'react-dom'
import { Link } from 'react-router'
import { currentMark, itemClass, type NavItem } from './navItems'

// Long enough for the pointer to cut a corner on its way to the menu.
const CLOSE_AFTER_MS = 200

/** An item whose pages open in a menu beside its icon. `icon` is the item's content, as the other rows draw it. */
export function IconMenu({ item, pages, icon }: { item: NavItem; pages: NavItem[]; icon: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const link = useRef<HTMLAnchorElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const closing = useRef<number>(undefined)
  // A click does not say what made it in older Safari, so the pointer's kind is kept from its press.
  const pointer = useRef('')
  // The menu is fixed, because the list around the icon scrolls.
  const [at, setAt] = useState<{ left: number; top: number } | null>(null)
  const isOpen = at !== null

  const stay = () => window.clearTimeout(closing.current)
  const open = () => {
    stay()
    const rect = box.current!.getBoundingClientRect()
    // 5: the card's 1px rule and 4px padding, so the first row stands beside the icon.
    setAt({ left: rect.right, top: rect.top - 5 })
  }
  const close = () => {
    stay()
    // The focus would drop to <body> with the menu.
    if (menu.current?.contains(document.activeElement)) link.current?.focus()
    setAt(null)
  }
  const closeSoon = () => {
    stay()
    closing.current = window.setTimeout(close, CLOSE_AFTER_MS)
  }

  // A leave can start the timer before the menu it closes has rendered.
  useEffect(() => () => window.clearTimeout(closing.current), [])

  useLayoutEffect(() => {
    const shown = menu.current
    if (shown && at) shown.style.top = `${Math.max(0, Math.min(at.top, window.innerHeight - shown.offsetHeight))}px`
  }, [at])

  useEffect(() => {
    if (!isOpen) return
    const shut = () => setAt(null)
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.stopPropagation() // the page's own Esc shortcuts listen on window
      if (box.current?.contains(document.activeElement)) link.current?.focus()
      shut()
    }
    const onPress = (event: Event) => { if (!box.current?.contains(event.target as Node)) shut() }
    // Only a scroll that moves the icon: the Live log scrolls itself.
    const onScroll = (event: Event) => { if ((event.target as Node).contains(box.current)) shut() }
    document.addEventListener('keydown', onKey, true)
    document.addEventListener('pointerdown', onPress, true)
    document.addEventListener('scroll', onScroll, true)
    window.addEventListener('resize', shut)
    return () => {
      window.clearTimeout(closing.current)
      document.removeEventListener('keydown', onKey, true)
      document.removeEventListener('pointerdown', onPress, true)
      document.removeEventListener('scroll', onScroll, true)
      window.removeEventListener('resize', shut)
    }
  }, [isOpen])

  const mark = currentMark(item, false)
  // The item's own count is the sum of its pages'; in the menu they show theirs.
  const rows = [{ ...item, count: undefined }, ...pages]

  return (
    <div
      ref={box}
      className="relative flex shrink-0 flex-col"
      onPointerEnter={(e) => { if (e.pointerType === 'mouse') open() }}
      onPointerLeave={(e) => { if (e.pointerType === 'mouse') closeSoon() }}
      // Safari gives no related target for a click on a link; closing then would lose the click.
      onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) close() }}
    >
      <Link
        ref={link}
        to={item.to}
        aria-current={mark}
        aria-expanded={isOpen}
        className={itemClass({ isActive: mark !== undefined })}
        onPointerDown={(e) => { pointer.current = e.pointerType }}
        onClick={(e) => {
          // A finger cannot hover: its first tap only opens the menu.
          if (pointer.current === 'touch' && !isOpen) {
            e.preventDefault()
            open()
          } else close()
          pointer.current = ''
        }}
        onKeyDown={(e) => {
          pointer.current = ''
          if (e.key !== 'ArrowRight' || e.altKey || e.ctrlKey || e.metaKey) return
          e.preventDefault()
          flushSync(open)
          menu.current?.querySelector('a')?.focus({ preventScroll: true })
        }}
      >
        {icon}
      </Link>
      {at && (
        // The padding is inside the menu's box, so the pointer crosses no gap on its way to it.
        <div ref={menu} role="group" aria-label={item.label} style={at} className="fixed z-50 pl-3">
          <div className="flex w-48 flex-col gap-0.5 rounded-card border border-rule bg-surface p-1">
            {rows.map(({ to, label, icon: Icon, count, isActive }) => (
              <Link key={to} to={to} onClick={close} aria-current={isActive ? 'page' : undefined} className={itemClass({ isActive: isActive === true })}>
                <Icon size={15} aria-hidden="true" />
                {/* `wide:` is off here, inside the narrow rail, so the row is written out. */}
                <span className="flex-1">{label}</span>
                {count ? <span className="min-w-5 rounded-full bg-ochre-tint px-1.5 text-center text-meta font-semibold text-ochre-ink">{count}</span> : null}
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
