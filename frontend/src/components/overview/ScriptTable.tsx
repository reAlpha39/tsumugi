import { useId, useState, type JSX } from 'react'
import { Link } from 'react-router'
import type { OverviewFile } from '../../types'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import { SortHeading } from '../common/SortHeading'
import { linesText, scriptsText } from '../routes/routeText'
import { sortScripts, sumOf, type ScriptSort, type SortKey } from './figures'
import { LinesBar } from './LinesBar'

const count = (n: number): string => n.toLocaleString('en-US')
const countOrBlank = (n: number): string => (n ? count(n) : '')

// The header stays while the list scrolls; above the rows, whose links are positioned.
const HEAD = 'sticky top-0 z-10 border-b border-rule bg-surface px-3 py-2 text-meta font-medium text-muted'
// Up to 720 px a row is a grid: name and Triage, with the bar under them.
// The transform keeps the row's link inside the row in WebKit (Safari), which ignores `relative` on a `tr`.
const ROW = 'relative [transform:translate(0)] hover:bg-indigo-tint max-[720px]:grid max-[720px]:min-h-10 max-[720px]:grid-cols-[minmax(0,1fr)_auto] max-[720px]:content-center max-[720px]:gap-x-3 max-[720px]:border-b max-[720px]:border-rule max-[720px]:px-4 max-[720px]:py-2 max-[720px]:last:border-b-0'
const CELL = 'border-b border-rule px-3 py-2 min-[720px]:group-last:border-b-0 max-[720px]:border-0 max-[720px]:p-0'

function Row({ slug, file }: { slug: string; file: OverviewFile }) {
  return (
    <tr className={`group ${ROW}`}>
      <td className={`${CELL} pl-4`}>
        {/* The link covers its row, so the row is one target and one tab stop. */}
        <Link to={`/p/${slug}/lines?file=${file.id}`} title={file.path} className="block truncate after:absolute after:inset-0">
          {file.path}
        </Link>
      </td>
      <td className={`${CELL} max-[720px]:col-span-full max-[720px]:row-start-2`}>
        <span className="flex items-center gap-3">
          <LinesBar sum={file} className="max-w-40" />
          <span className="min-w-[14ch] shrink-0 text-meta text-muted">{`${count(file.done)} of ${count(file.lines)}`}</span>
        </span>
      </td>
      <td className={`${CELL} text-right max-[720px]:hidden`}>{countOrBlank(file.drafted)}</td>
      <td className={`${CELL} pr-4 text-right font-semibold text-ochre-ink max-[720px]:col-start-2 max-[720px]:row-start-1`}>
        {countOrBlank(file.triage)}
        {/* Where the header is hidden, the number has to say what it counts. */}
        {file.triage > 0 && <span className="sr-only min-[720px]:hidden"> in Triage</span>}
      </td>
    </tr>
  )
}

interface ScriptTableProps {
  slug: string
  title: string
  files: OverviewFile[]
  /** `files` are in story order: the table opens on it, else on Progress. Read once, so key the table by what it lists. */
  isStory: boolean
  empty: string
}

/** The scripts of a route, or of the whole game, with how far each one is. */
export function ScriptTable({ slug, title, files, isStory, empty }: ScriptTableProps): JSX.Element {
  const headingId = useId()
  const [sort, setSort] = useState<ScriptSort>(isStory ? { key: 'script', dir: 'asc' } : { key: 'progress', dir: 'desc' })

  const onSort = (key: SortKey) => {
    const start = key === 'script' ? 'asc' : 'desc'
    setSort((old) => ({ key, dir: old.key !== key ? start : old.dir === 'asc' ? 'desc' : 'asc' }))
  }
  const heading = { sort: sort.key, dir: sort.dir, onSort }
  const { lines } = sumOf(files)

  return (
    <Card as="section" aria-labelledby={headingId} className="flex min-h-[260px] flex-1 flex-col overflow-hidden max-[1000px]:max-h-[620px] max-[1000px]:flex-none">
      <div className="flex shrink-0 items-center justify-between gap-3 border-b border-rule px-4 py-3">
        <h2 id={headingId} title={title} className="truncate text-pane font-semibold">{title}</h2>
        {files.length > 0 && (
          <span className="shrink-0 text-meta text-muted">
            {`${scriptsText(files.length)}, ${linesText(lines)}`}
          </span>
        )}
      </div>
      {files.length === 0 ? (
        <p className="px-4 py-3 text-body text-muted">{empty}</p>
      ) : (
        // scroll-pt: a row reached by Tab stops below the header, not under it.
        <ScrollRegion label="Script list" className="flex-1 scroll-pt-9">
          <table className="w-full table-fixed border-separate border-spacing-0 text-left text-body max-[720px]:block">
            <thead className="max-[720px]:hidden">
              <tr>
                <SortHeading label="Script" sortKey="script" className={`${HEAD} w-[38%] pl-4 text-left`} {...heading} />
                <SortHeading label="Progress" sortKey="progress" className={`${HEAD} text-left`} {...heading} />
                <SortHeading label="Drafted" sortKey="drafted" className={`${HEAD} w-22`} end {...heading} />
                <SortHeading label="Triage" sortKey="triage" className={`${HEAD} w-22 pr-4`} end {...heading} />
              </tr>
            </thead>
            <tbody className="max-[720px]:block">
              {sortScripts(files, sort).map((file) => (
                <Row key={file.id} slug={slug} file={file} />
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
    </Card>
  )
}
