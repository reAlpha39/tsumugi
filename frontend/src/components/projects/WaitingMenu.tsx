import { Inbox } from 'lucide-react'
import { useEffect, useId, useRef, useState, type JSX } from 'react'
import { Link } from 'react-router'
import type { WaitingProject } from './projectList'

const LINK = 'whitespace-nowrap hover:underline'

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

function buttonName(count: number): string {
  return count === 0 ? 'Waiting on you' : `Waiting on you, ${plural(count, 'project', 'projects')}`
}

function WaitingRow({ item, onFollow }: { item: WaitingProject; onFollow: () => void }): JSX.Element {
  const base = `/p/${item.project.id}`
  return (
    <li className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-t border-rule px-4 py-2">
      <span className="min-w-0 flex-1 basis-32 truncate font-medium">{item.project.title}</span>
      <span className="flex flex-wrap gap-x-4 gap-y-1">
        {item.run && (
          <Link to={`${base}/pipeline`} onClick={onFollow} className={`${LINK} inline-flex items-center gap-1.5 text-indigo`}>
            <span aria-hidden="true" className="h-2 w-2 rounded-full bg-current motion-safe:animate-pulse" />
            {`${item.run.label} ${item.run.started}`}
          </Link>
        )}
        {item.triage > 0 && (
          <Link to={`${base}/triage`} onClick={onFollow} className={`${LINK} text-ochre-ink`}>
            {`${item.triage} in Triage`}
          </Link>
        )}
        {item.proposals > 0 && (
          <Link to={`${base}/reference`} onClick={onFollow} className={`${LINK} text-ochre-ink`}>
            {plural(item.proposals, 'proposal', 'proposals')}
          </Link>
        )}
      </span>
    </li>
  )
}

/** The Projects page's "Waiting on you": a header button that opens one row per project waiting on the owner. */
export function WaitingMenu({ projects }: { projects: WaitingProject[] }): JSX.Element {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const panelId = useId()
  const headingId = useId()
  const count = projects.length
  const running = projects.some((p) => p.run)

  useEffect(() => {
    if (!open) return
    function outside(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    // On the document, not the menu: Safari and Firefox do not focus a clicked button, so focus may be on the page.
    function escape(e: globalThis.KeyboardEvent) {
      if (e.key !== 'Escape') return
      e.preventDefault()
      setOpen(false)
      buttonRef.current?.focus()
    }
    document.addEventListener('mousedown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('mousedown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={buttonRef}
        type="button"
        aria-label={buttonName(count)}
        aria-expanded={open}
        aria-controls={panelId}
        data-running={running || undefined}
        onClick={() => setOpen(!open)}
        className="flex h-8 items-center gap-1.5 rounded-control px-2 text-muted hover:bg-paper"
      >
        <span className="relative flex">
          <Inbox size={16} aria-hidden="true" />
          {running && (
            <span aria-hidden="true" className="absolute -right-1 -top-1 h-2 w-2 rounded-full bg-indigo-solid motion-safe:animate-pulse" />
          )}
        </span>
        {count > 0 && (
          <span className="min-w-5 rounded-full bg-ochre-tint px-1.5 text-center text-meta font-semibold leading-4 text-ochre-ink">{count}</span>
        )}
      </button>
      {open && (
        <section
          id={panelId}
          aria-labelledby={headingId}
          className="absolute right-0 top-full z-20 mt-1 max-h-[70vh] w-[440px] overflow-y-auto rounded-card border border-rule bg-surface shadow-md max-[720px]:fixed max-[720px]:inset-x-2 max-[720px]:top-12 max-[720px]:w-auto"
        >
          <h2 id={headingId} className="px-4 pb-2 pt-3 text-pane font-semibold">Waiting on you</h2>
          {count === 0 ? (
            <p className="border-t border-rule px-4 py-3 text-muted">Nothing waiting.</p>
          ) : (
            <ul className="pb-1">
              {projects.map((item) => (
                <WaitingRow key={item.project.id} item={item} onFollow={() => setOpen(false)} />
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  )
}
