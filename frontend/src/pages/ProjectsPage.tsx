import { Check, Circle, Square, TriangleAlert, X, type LucideIcon } from 'lucide-react'
import { useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Card } from '../components/common/Card'
import { dangerButton, secondaryButton } from '../components/common/buttons'
import { LAN_HINT } from '../components/common/hostActions'
import { ThemeSwitch } from '../components/layout/ThemeSwitch'
import { NewProjectFlow } from '../components/projects/NewProjectFlow'
import { HostActionsContext } from '../context'
import { ApiError, deleteProject, listProjects } from '../services/api'
import type { JobStatus, ProjectOut } from '../types'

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

function LastRun({ run }: { run: ProjectOut['last_run'] }) {
  if (!run) return <span className="text-muted">Never</span>
  const { word, icon: Icon, color } = LAST_RUN[run.status]
  return (
    <span className="inline-flex items-center gap-1">
      <Icon size={14} aria-hidden="true" className={color} />
      {word}, {formatDate(run.finished_at ?? run.created_at)}
    </span>
  )
}

function Done({ project }: { project: ProjectOut }) {
  const { accepted, reviewed, approved, total } = project.progress
  const done = accepted + reviewed + approved
  return (
    <div className="flex items-center gap-3">
      <div
        role="progressbar"
        aria-label={`${project.title} progress`}
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        className="h-2 w-40 border border-rule bg-surface"
      >
        <div className="h-full bg-indigo-solid" style={{ width: total ? `${Math.min(100, (done / total) * 100)}%` : 0 }} />
      </div>
      <span>
        {done} of {total} done
      </span>
    </div>
  )
}

function DeleteDialog({ project, onCancel, onDeleted }: { project: ProjectOut; onCancel: () => void; onDeleted: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const cancelRef = useRef<HTMLButtonElement>(null)
  const deleteRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    cancelRef.current?.focus()
    return () => previous?.focus()
  }, [])
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape' && !busy) { e.preventDefault(); onCancel() }
      if (e.key === 'Tab' && busy) e.preventDefault()
      else if (e.key === 'Tab') {
        if (e.shiftKey && document.activeElement === cancelRef.current) { e.preventDefault(); deleteRef.current?.focus() }
        else if (!e.shiftKey && document.activeElement === deleteRef.current) { e.preventDefault(); cancelRef.current?.focus() }
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [busy, onCancel])

  async function remove() {
    if (busy) return
    setBusy(true)
    setError('')
    try { await deleteProject(project.id); onDeleted() }
    catch (e) { setError(e instanceof ApiError ? e.detail ?? 'Could not delete project.' : 'Could not delete project.') }
    finally { setBusy(false) }
  }

  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-paper/70 p-4">
    <Card role="alertdialog" aria-modal="true" aria-labelledby="delete-project-heading" className="flex w-full max-w-md flex-col gap-3 p-5">
      <h2 id="delete-project-heading" className="text-section font-semibold">Delete {project.title}?</h2>
      <p>This will permanently delete the project workspace, including its translations and history. The game folder and any installed patch will be left untouched.</p>
      {error && <p role="alert" className="text-crimson">{error}</p>}
      <div className="mt-2 flex justify-end gap-2">
        <button ref={cancelRef} type="button" className={secondaryButton} disabled={busy} onClick={onCancel}>Cancel</button>
        <button ref={deleteRef} type="button" className={dangerButton} disabled={busy} onClick={() => void remove()}>{busy ? 'Deleting…' : 'Delete project'}</button>
      </div>
    </Card>
  </div>
}

export function ProjectsPage() {
  const [projects, setProjects] = useState<ProjectOut[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [deleting, setDeleting] = useState<ProjectOut | null>(null)
  const hostActions = useContext(HostActionsContext)

  useEffect(() => {
    let current = true
    listProjects().then(
      (loaded) => current && setProjects(loaded),
      () => current && setFailed(true),
    )
    return () => {
      current = false
    }
  }, [])

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-8 p-6">
      <Card as="section" aria-labelledby="projects" className="p-6">
        <div className="flex items-center justify-between">
          <h1 id="projects" className="text-page font-semibold">
            Projects
          </h1>
          <ThemeSwitch />
        </div>
        {failed && <p className="mt-3 text-crimson">Could not load the projects.</p>}
        {projects?.length === 0 && <p className="mt-3 text-muted">No projects yet. Create the first one below.</p>}
        {projects && projects.length > 0 && (
          <table className="mt-3 w-full text-left">
            <thead>
              <tr className="border-b border-rule text-meta text-muted">
                <th className="py-2 pr-4 font-medium">Title</th>
                <th className="py-2 pr-4 font-medium">Progress</th>
                <th className="py-2 pr-4 font-medium">Triage</th>
                <th className="py-2 font-medium">Last run</th>
                <th className="py-2"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {projects.map((project) => (
                <tr key={project.id} className="border-b border-rule">
                  <td className="py-2 pr-4">
                    <Link to={`/p/${project.id}/overview`} className="font-medium text-indigo hover:underline">
                      {project.title}
                    </Link>
                  </td>
                  <td className="py-2 pr-4">
                    <Done project={project} />
                  </td>
                  <td className="py-2 pr-4 font-semibold text-ochre-ink">{project.progress.needs_you}</td>
                  <td className="py-2">
                    <LastRun run={project.last_run} />
                  </td>
                  <td className="py-2 text-right"><button type="button" className={secondaryButton} disabled={!hostActions} aria-label={`Delete ${project.title}`} onClick={() => setDeleting(project)}>Delete</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {!hostActions && projects && projects.length > 0 && <p className="mt-3 text-muted">{LAN_HINT}</p>}
      </Card>
      <Card className="p-6">
        <NewProjectFlow />
      </Card>
      {deleting && <DeleteDialog project={deleting} onCancel={() => setDeleting(null)} onDeleted={() => { setProjects((items) => items?.filter((p) => p.id !== deleting.id) ?? null); setDeleting(null) }} />}
    </div>
  )
}
