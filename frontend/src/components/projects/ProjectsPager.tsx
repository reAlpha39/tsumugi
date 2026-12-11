import type { JSX } from 'react'
import { secondaryButton } from '../common/buttons'
import { PAGE_SIZES, type Page } from './projectList'
import { SELECT } from './ProjectsToolbar'

interface ProjectsPagerProps {
  paged: Page<unknown>
  /** Projects in the searched and filtered list. */
  count: number
  size: number
  onPage: (page: number) => void
  onSize: (size: number) => void
}

/** The list's footer: which projects show, rows per page, and Previous / Next. */
export function ProjectsPager({ paged, count, size, onPage, onSize }: ProjectsPagerProps): JSX.Element {
  const noun = count === 1 ? 'project' : 'projects'
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-rule px-5 py-2.5 text-meta text-muted">
      <p className="mr-auto">{`${paged.first}–${paged.last} of ${count} ${noun}`}</p>
      <label className="flex items-center gap-2">
        Rows
        <select value={size} onChange={(e) => onSize(Number(e.target.value))} className={SELECT}>
          {PAGE_SIZES.map((n) => (
            <option key={n} value={n}>{n}</option>
          ))}
        </select>
      </label>
      <div className="flex gap-2">
        <button type="button" className={secondaryButton} disabled={paged.page <= 1} onClick={() => onPage(paged.page - 1)}>
          Previous
        </button>
        <button type="button" className={secondaryButton} disabled={paged.page >= paged.pages} onClick={() => onPage(paged.page + 1)}>
          Next
        </button>
      </div>
    </div>
  )
}
