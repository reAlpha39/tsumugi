import type { JSX, ReactNode } from 'react'
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react'
import { PAGE_SIZES, pageWindow, type Page } from './projectList'
import { SELECT } from './ProjectsToolbar'

interface ProjectsPagerProps {
  paged: Page<unknown>
  /** Projects in the searched and filtered list. */
  count: number
  size: number
  onPage: (page: number) => void
  onSize: (size: number) => void
}

const STEP = 'inline-flex h-8 min-w-7 items-center justify-center rounded-control px-1.5 text-body tabular-nums'
const IDLE = `${STEP} text-ink hover:bg-paper disabled:opacity-40 disabled:hover:bg-transparent`
const CURRENT = `${STEP} bg-indigo-solid text-white`

/** The list's footer: rows per page on the left, the pages in the middle, which projects show on the right. */
export function ProjectsPager({ paged, count, size, onPage, onSize }: ProjectsPagerProps): JSX.Element {
  const { page, pages } = paged
  const near = pageWindow(page, pages)
  const step = (label: string, to: number, off: boolean, icon: ReactNode) => (
    <button type="button" aria-label={label} className={IDLE} disabled={off} onClick={() => onPage(to)}>
      {icon}
    </button>
  )
  const gap = <span aria-hidden="true" className="w-4 text-center">…</span>
  return (
    <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-x-4 gap-y-2 border-t border-rule px-5 py-2.5 text-meta text-muted max-[720px]:grid-cols-2">
      <label className="flex items-center gap-2 justify-self-start">
        Rows
        <select value={size} onChange={(e) => onSize(Number(e.target.value))} className={SELECT}>
          {PAGE_SIZES.map((n) => (
            <option key={n} value={n}>{n}</option>
          ))}
        </select>
      </label>
      <nav aria-label="Pages" className="flex items-center gap-1 justify-self-center max-[720px]:col-span-2 max-[720px]:row-start-2">
        {step('First', 1, page <= 1, <ChevronsLeft size={16} />)}
        {step('Previous', page - 1, page <= 1, <ChevronLeft size={16} />)}
        {near.before && gap}
        {near.pages.map((n) => (
          <button key={n} type="button" className={n === page ? CURRENT : IDLE}
            aria-current={n === page ? 'page' : undefined} onClick={() => onPage(n)}>
            {n}
          </button>
        ))}
        {near.after && gap}
        {step('Next', page + 1, page >= pages, <ChevronRight size={16} />)}
        {step('Last', pages, page >= pages, <ChevronsRight size={16} />)}
      </nav>
      <p className="justify-self-end tabular-nums max-[720px]:col-start-2 max-[720px]:row-start-1">{`${paged.first}–${paged.last} of ${count}`}</p>
    </div>
  )
}
