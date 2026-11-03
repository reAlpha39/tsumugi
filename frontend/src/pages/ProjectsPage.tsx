import { useContext, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Card } from '../components/common/Card'
import { primaryButton } from '../components/common/buttons'
import { LAN_HINT } from '../components/common/hostActions'
import { AppHeader } from '../components/layout/AppHeader'
import { DeleteDialog } from '../components/projects/DeleteDialog'
import { ProjectsTable } from '../components/projects/ProjectsTable'
import { ProjectsToolbar } from '../components/projects/ProjectsToolbar'
import { WaitingCard } from '../components/projects/WaitingCard'
import { filterProjects, sortProjects, statusCounts, waitingRows } from '../components/projects/projectList'
import { useListFilters } from '../components/projects/useListFilters'
import { HostActionsContext } from '../context'
import { listProjects } from '../services/api'
import type { ProjectOut } from '../types'

export function ProjectsPage() {
  const [projects, setProjects] = useState<ProjectOut[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [deleting, setDeleting] = useState<ProjectOut | null>(null)
  const hostActions = useContext(HostActionsContext)
  const filters = useListFilters()
  const searchRef = useRef<HTMLInputElement>(null)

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

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || deleting) return
      if (target?.closest('input, textarea, select, [contenteditable="true"]')) return
      if (!searchRef.current) return
      e.preventDefault()
      searchRef.current.focus()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [deleting])

  const { q, status, engine, sort } = filters
  const { shown, counts } = useMemo(() => {
    const searched = filterProjects(projects ?? [], { q, status: 'all', engine })
    return { counts: statusCounts(searched), shown: sortProjects(filterProjects(searched, { q, status, engine }), sort) }
  }, [projects, q, status, engine, sort])
  const waiting = useMemo(() => waitingRows(projects ?? []), [projects])

  const total = projects?.length ?? 0
  const noun = total === 1 ? 'project' : 'projects'
  const isFiltered = !!(q.trim() || status !== 'all' || engine)

  return (
    <>
      <AppHeader />
      <main className="mx-auto flex max-w-5xl flex-col gap-4 p-4 min-[720px]:p-6">
        <div className="flex items-center justify-between gap-4">
          <h1 className="text-page font-semibold">Projects</h1>
          <Link to="/new" className={primaryButton}>New project</Link>
        </div>
        {failed && <p className="text-crimson">Could not load the projects.</p>}
        {projects?.length === 0 && <p className="text-muted">No projects yet.</p>}
        {projects && total > 0 && (
          <>
            <WaitingCard rows={waiting} />
            <Card as="section" aria-labelledby="all-projects">
              <h2 id="all-projects" className="sr-only">All projects</h2>
              <ProjectsToolbar counts={counts} filters={filters} searchRef={searchRef} />
              {shown.length > 0 ? (
                <ProjectsTable projects={shown} query={q} canDelete={hostActions} onDelete={setDeleting} />
              ) : (
                <p className="px-5 py-8 text-center text-muted">
                  {q.trim() ? `No project matches "${q.trim()}".` : 'No project here.'}{' '}
                  <button
                    type="button"
                    className="text-indigo hover:underline"
                    onClick={() => {
                      filters.clear()
                      searchRef.current?.focus()
                    }}
                  >
                    Clear the search and filters
                  </button>
                </p>
              )}
              <p className="border-t border-rule px-5 py-2.5 text-meta text-muted">
                {isFiltered ? `Showing ${shown.length} of ${total} ${noun}` : `${total} ${noun}`}
              </p>
            </Card>
            {!hostActions && <p className="text-muted">{LAN_HINT}</p>}
          </>
        )}
      </main>
      {deleting && (
        <DeleteDialog
          project={deleting}
          onCancel={() => setDeleting(null)}
          onDeleted={() => {
            setProjects((items) => items?.filter((p) => p.id !== deleting.id) ?? null)
            setDeleting(null)
          }}
        />
      )}
    </>
  )
}
