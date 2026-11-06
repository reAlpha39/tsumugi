import { useEffect, useRef, useState } from 'react'
import { PARSER_GROUPS, PARSER_KEYS } from './parserKeys'

export function AddSettingMenu({ config, onAdd, onEditJson }: { config: Record<string, unknown>; onAdd: (key: string) => void; onEditJson: () => void }) {
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const options = PARSER_KEYS.filter(({ key }) => !Object.hasOwn(config, key))
  useEffect(() => {
    if (!open) return
    const resize = () => { if (menu.current) menu.current.style.maxHeight = `${Math.max(0, Math.min(window.innerHeight * 0.7, window.innerHeight - menu.current.getBoundingClientRect().top - 8))}px` }
    resize()
    window.addEventListener('resize', resize)
    window.addEventListener('scroll', resize, true)
    root.current?.querySelector<HTMLElement>('[role=menuitem]:not([data-json])')?.focus()
    const outside = (event: MouseEvent) => { if (!root.current?.contains(event.target as Node)) { setOpen(false); button.current?.focus() } }
    document.addEventListener('mousedown', outside)
    return () => {
      document.removeEventListener('mousedown', outside)
      window.removeEventListener('resize', resize)
      window.removeEventListener('scroll', resize, true)
    }
  }, [open])
  const add = (key: string) => { setOpen(false); onAdd(key) }
  return <div ref={root} className="relative">
    <button ref={button} type="button" className="rounded-control border border-rule bg-surface px-3 py-1.5" aria-expanded={open} onClick={() => { setActive(0); setOpen(!open) }}>+ Add setting</button>
    {open && <div ref={menu} role="menu" aria-label="Add a parser setting" className="absolute right-0 z-20 mt-1 max-h-[70vh] w-80 overflow-auto rounded-card border border-rule bg-surface p-2 shadow-lg" onKeyDown={(event) => {
      if (event.key === 'Escape') { event.preventDefault(); setOpen(false); button.current?.focus() }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); const next = (active + (event.key === 'ArrowDown' ? 1 : options.length - 1)) % Math.max(1, options.length); setActive(next); root.current?.querySelectorAll<HTMLElement>('[role=menuitem]:not([data-json])')[next]?.focus() }
    }}>
      {PARSER_GROUPS.map((group) => {
        const keys = options.filter((spec) => spec.group === group.id)
        return <div key={group.id} className="mb-2">
          <div className="flex items-center justify-between px-2 py-1 text-xs font-medium text-muted"><span>{group.label}</span><span className="rounded-full border border-rule px-2">{group.when === 'reimport' ? 'After a re-import' : 'On the next Build'}</span></div>
          {keys.length ? keys.map((spec) => <button key={spec.key} role="menuitem" type="button" tabIndex={-1} className={`block w-full rounded-control px-2 py-1.5 text-left ${options[active]?.key === spec.key ? 'bg-paper' : ''}`} onFocus={() => setActive(options.indexOf(spec))} onMouseEnter={() => setActive(options.indexOf(spec))} onClick={() => add(spec.key)}><span className="block">{spec.label}</span><span className="block text-xs text-muted">{spec.help} Default: {spec.defaultWords}</span></button>) : <p className="px-2 py-1 text-xs text-muted">All are added.</p>}
        </div>
      })}
      <button role="menuitem" data-json="true" type="button" className="w-full border-t border-rule px-2 py-2 text-left text-indigo" onClick={() => { setOpen(false); onEditJson() }}>Edit as JSON</button>
    </div>}
  </div>
}
