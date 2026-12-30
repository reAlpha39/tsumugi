import { Flag, Inbox, SlidersHorizontal } from 'lucide-react'
import { useEffect, useId, useRef, useState, type JSX } from 'react'
import { Link } from 'react-router'
import type { WaitingProject } from './projectList'

const PILL = 'inline-block min-w-6 rounded-full bg-ochre-tint px-1.5 text-center text-meta font-semibold leading-5 text-ochre-ink tabular-nums hover:underline'
const HEAD = 'px-2 pb-1.5 text-right text-meta font-normal text-muted'

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

function buttonName(count: number): string {
  return count === 0 ? 'Waiting for you' : `Waiting for you, ${plural(count, 'project', 'projects')}`
}

function Count({ n, to, label, onFollow, edge = '' }: { n: number; to: string; label: string; onFollow: () => void; edge?: string }): JSX.Element {
  return (
    <td className={`px-2 py-1.5 text-right ${edge}`}>
      {n > 0 && <Link to={to} aria-label={label} onClick={onFollow} className={PILL}>{n}</Link>}
    </td>
  )
}

function WaitingRow({ item, onFollow }: { item: WaitingProject; onFollow: () => void }): JSX.Element {
  const base = `/p/${item.project.id}`
  return (
    <tr className="hover:bg-paper">
      <th scope="row" className="max-w-0 py-1.5 pl-4 pr-2 text-left font-normal">
        <span className="flex min-w-0 items-center gap-2">
          {item.run && <span aria-hidden="true" className="h-2 w-2 shrink-0 rounded-full bg-indigo-solid motion-safe:animate-pulse" />}
          <Link to={`${base}/overview`} onClick={onFollow} className="truncate text-ink hover:underline">
            {item.project.title}
          </Link>
          {item.run && (
            <Link to={`${base}/pipeline`} onClick={onFollow} className="shrink-0 whitespace-nowrap text-meta text-indigo hover:underline">
              {`${item.run.label} ${item.run.started}`}
            </Link>
          )}
        </span>
      </th>
      <Count n={item.triage} to={`${base}/triage`} label={`${item.triage} in Triage`} onFollow={onFollow} />
      <Count n={item.proposals} to={`${base}/reference`} label={plural(item.proposals, 'proposal', 'proposals')} onFollow={onFollow} edge="pr-4" />
    </tr>
  )
}

/** The Projects page's "Waiting for you": a header button that opens one row per project waiting on the owner. */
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
          className="absolute right-0 top-full z-20 mt-4 flex max-h-[70vh] w-[420px] flex-col overflow-hidden rounded-card border border-rule bg-surface shadow-md max-[720px]:fixed max-[720px]:inset-x-2 max-[720px]:top-14 max-[720px]:w-auto"
        >
          <div className="flex shrink-0 items-baseline justify-between px-4 pb-2 pt-3">
            <h2 id={headingId} className="text-pane font-semibold">Waiting for you</h2>
            {count > 0 && <span className="text-meta text-muted">{plural(count, 'project', 'projects')}</span>}
          </div>
          {count === 0 ? (
            <p className="border-t border-rule px-4 py-3 text-muted">Nothing waiting.</p>
          ) : (
            <div className="min-h-0 overflow-y-auto pb-2">
            <table className="w-full table-fixed border-collapse text-body">
              {/* Sticky inside the scroll box; the inset shadow is the rule, which a sticky border would leave behind. */}
              <thead className="sticky top-0 z-10 [&_th]:bg-surface [&_th]:shadow-[inset_0_-1px_0_var(--rule)]">
                <tr>
                  <th scope="col" className="pb-1.5 pl-4 text-left text-meta font-normal text-muted">Project</th>
                  <th scope="col" className={`${HEAD} w-20`}>
                    <span className="inline-flex items-center gap-1"><Flag size={12} aria-hidden="true" />Triage</span>
                  </th>
                  <th scope="col" className={`${HEAD} w-24 pr-4`}>
                    <span className="inline-flex items-center gap-1"><SlidersHorizontal size={12} aria-hidden="true" />Reference</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {projects.map((item) => (
                  <WaitingRow key={item.project.id} item={item} onFollow={() => setOpen(false)} />
                ))}
              </tbody>
            </table>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
