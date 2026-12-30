import { Check, Circle, Square, TriangleAlert, X, type LucideIcon } from 'lucide-react'
import type { JSX } from 'react'
import { Link } from 'react-router'
import type { JobStatus, ProjectOut } from '../../types'
import { SortHeading } from '../common/SortHeading'
import { RowMenu } from './RowMenu'
import { doneLines, ENGINE_LABELS, matchesSearch, splitMatch, type SortDir, type SortKey } from './projectList'

const LAST_RUN: Record<JobStatus, { word: string; icon: LucideIcon; color?: string }> = {
  done: { word: 'Finished', icon: Check },
  done_with_errors: { word: 'Finished with errors', icon: TriangleAlert, color: 'text-ochre-ink' },
  cancelled: { word: 'Stopped', icon: Square },
  failed: { word: 'Failed', icon: X },
  queued: { word: 'Queued', icon: Circle },
  running: { word: 'Running', icon: Circle },
  paused: { word: 'Paused', icon: Circle },
}

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

function Highlight({ text, query }: { text: string; query: string }): JSX.Element {
  const parts = splitMatch(text, query)
  if (!parts) return <>{text}</>
  return (
    <>
      {parts[0]}
      <mark className="rounded-sm bg-ochre-tint text-inherit">{parts[1]}</mark>
      {parts[2]}
    </>
  )
}

function LastRun({ run }: { run: ProjectOut['last_run'] }): JSX.Element {
  if (!run) return <span className="text-muted">Never</span>
  if (run.status === 'running') {
    return (
      <span className="inline-flex items-center gap-1.5 font-medium text-indigo">
        <span aria-hidden="true" className="h-2 w-2 rounded-full bg-current motion-safe:animate-pulse" />
        Running
      </span>
    )
  }
  const { word, icon: Icon, color } = LAST_RUN[run.status]
  return (
    <span className="inline-flex items-center gap-1">
      <Icon size={14} aria-hidden="true" className={color} />
      {word}, {formatDate(run.finished_at ?? run.created_at)}
    </span>
  )
}

function Progress({ project }: { project: ProjectOut }): JSX.Element {
  const done = doneLines(project)
  const { total } = project.progress
  return (
    <div className="flex flex-col gap-1">
      <div
        role="progressbar"
        aria-label={`${project.title} progress`}
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        className="h-1.5 w-35 overflow-hidden rounded-full border border-rule bg-paper"
      >
        <div className="h-full bg-indigo-solid" style={{ width: total ? `${Math.min(100, (done / total) * 100)}%` : 0 }} />
      </div>
      <span className="text-meta text-muted">
        {done.toLocaleString('en-GB')} of {total.toLocaleString('en-GB')} lines
      </span>
    </div>
  )
}

const CELL = 'border-b border-rule px-3 py-3 align-middle max-[720px]:border-0 max-[720px]:p-0.5'
// The cells between the title and the menu take a full line each when the table stacks; the title and the menu share the first.
const FULL = 'max-[720px]:col-span-full'
// Shown only when the table stacks, where the column headings are gone.
const Prefix = ({ children }: { children: string }) => <span className="text-muted min-[720px]:hidden">{children}: </span>

const ROW = 'max-[720px]:grid max-[720px]:grid-cols-[1fr_auto] max-[720px]:border-b max-[720px]:border-rule max-[720px]:px-4 max-[720px]:py-3 max-[720px]:last:border-b-0 min-[720px]:last:[&>td]:border-b-0'

const WAIT_ROWS = 10
// About as wide as what each column usually holds, so the headings hardly move when the list lands. Stacked, three are enough.
const WAIT_CELLS = ['w-40', 'w-35', 'w-11 max-[720px]:hidden', 'w-5 max-[720px]:hidden', 'w-50', 'w-8 max-[720px]:hidden']

/** The rows before the list lands: one grey bar a cell, shown only when the wait is long (`shown-late`). */
function WaitRows(): JSX.Element {
  return (
    <tbody aria-hidden="true">
      {Array.from({ length: WAIT_ROWS }, (_, row) => (
        <tr key={row} className={`${ROW} min-[720px]:h-[61px]`}>
          {WAIT_CELLS.map((cell, i) => (
            <td key={cell} className={`${CELL} ${FULL} ${i === 0 ? 'pl-5 max-[720px]:pl-0.5' : ''}`}>
              <span className={`shown-late block h-2.5 rounded-full bg-rule max-[720px]:my-2 ${cell}`} />
            </td>
          ))}
        </tr>
      ))}
    </tbody>
  )
}

function Row({ project, query, canDelete, onDelete }: { project: ProjectOut; query: string; canDelete: boolean; onDelete: () => void }): JSX.Element {
  const needs = project.progress.needs_you
  const engine = ENGINE_LABELS[project.engine] ?? project.engine
  return (
    <tr className={ROW}>
      <td className={`${CELL} pl-5 max-[720px]:pl-0.5`}>
        <Link to={`/p/${project.id}/overview`} className="text-pane font-medium text-indigo hover:underline">
          <Highlight text={project.title} query={query} />
        </Link>
        <div className="text-meta text-muted">
          {engine}
          {project.developer && (
            <>, <Highlight text={project.developer} query={query} /></>
          )}
        </div>
        {matchesSearch(project, query) === 'folder' && (
          <div className="break-all text-meta text-muted"><Highlight text={project.game_path} query={query} /></div>
        )}
      </td>
      <td className={`${CELL} ${FULL}`}><Progress project={project} /></td>
      <td className={`${CELL} ${FULL}`}><Prefix>Lines</Prefix>{project.progress.total.toLocaleString('en-GB')}</td>
      <td className={`${CELL} ${FULL} ${needs > 0 ? 'font-semibold text-ochre-ink' : 'text-muted'}`}><Prefix>Triage</Prefix>{needs}</td>
      <td className={`${CELL} ${FULL}`}><Prefix>Last run</Prefix><LastRun run={project.last_run} /></td>
      <td className={`${CELL} pr-3 text-right max-[720px]:col-start-2 max-[720px]:row-start-1`}>
        <RowMenu project={project} canDelete={canDelete} onDelete={onDelete} />
      </td>
    </tr>
  )
}

const HEAD = 'border-b border-rule px-3 py-2.5 text-left text-meta font-medium text-muted'

interface ProjectsTableProps {
  /** Null while the list loads. */
  projects: ProjectOut[] | null
  query: string
  canDelete: boolean
  onDelete: (project: ProjectOut) => void
  sort: SortKey
  dir: SortDir
  onSort: (key: SortKey) => void
}

export function ProjectsTable({ projects, query, canDelete, onDelete, sort, dir, onSort }: ProjectsTableProps): JSX.Element {
  const heading = { sort, dir, onSort }
  return (
    <table className="w-full border-collapse text-left">
      <thead className="max-[720px]:hidden">
        <tr>
          <SortHeading label="Game" sortKey="title" className={`${HEAD} pl-5`} {...heading} />
          <SortHeading label="Progress" sortKey="progress" className={HEAD} {...heading} />
          <SortHeading label="Lines" sortKey="lines" className={HEAD} {...heading} />
          <SortHeading label="Triage" sortKey="triage" className={HEAD} {...heading} />
          <SortHeading label="Last run" sortKey="recent" className={HEAD} {...heading} />
          <th className={HEAD}><span className="sr-only">Actions</span></th>
        </tr>
      </thead>
      {projects ? (
        <tbody>
          {projects.map((p) => (
            <Row key={p.id} project={p} query={query} canDelete={canDelete} onDelete={() => onDelete(p)} />
          ))}
        </tbody>
      ) : (
        <WaitRows />
      )}
    </table>
  )
}
