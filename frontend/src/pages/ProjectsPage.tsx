import { useContext, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Card } from '../components/common/Card'
import { NoticeBox } from '../components/common/NoticeBox'
import { primaryButton } from '../components/common/buttons'
import { LAN_HINT } from '../components/common/hostActions'
import { AppHeader } from '../components/layout/AppHeader'
import { usePageTitle } from '../components/layout/usePageTitle'
import { DeleteDialog } from '../components/projects/DeleteDialog'
import { ProjectsTable } from '../components/projects/ProjectsTable'
import { ProjectsToolbar } from '../components/projects/ProjectsToolbar'
import { WaitingMenu } from '../components/projects/WaitingMenu'
import { filterProjects, sortProjects, statusCounts, waitingProjects } from '../components/projects/projectList'
import { pageOf } from '../components/common/paging'
import { Pager } from '../components/common/Pager'
import { usePageSize } from '../components/common/usePageSize'
import { useListFilters } from '../components/projects/useListFilters'
import { useSearchShortcut } from '../hooks/useSearchShortcut'
import { HostActionsContext, IsHostContext } from '../context'
import { listProjects } from '../services/api'
import type { ProjectOut } from '../types'

export function ProjectsPage() {
  usePageTitle('Projects')
  const [projects, setProjects] = useState<ProjectOut[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [deleting, setDeleting] = useState<ProjectOut | null>(null)
  const hostActions = useContext(HostActionsContext)
  const isHost = useContext(IsHostContext)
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

  useSearchShortcut(searchRef, !deleting)

  const { q, status, engine, sort, dir } = filters
  const { shown, counts } = useMemo(() => {
    const searched = filterProjects(projects ?? [], { q, status: 'all', engine })
    return { counts: statusCounts(searched), shown: sortProjects(filterProjects(searched, { q, status, engine }), sort, dir) }
  }, [projects, q, status, engine, sort, dir])
  const waiting = useMemo(() => waitingProjects(projects ?? []), [projects])

  const total = projects?.length ?? 0
  const loading = !projects && !failed
  const [size, setSize] = usePageSize('tsumugi.projects.pageSize')
  const paged = pageOf(shown, filters.page, size)

  return (
    <>
      <AppHeader actions={projects && projects.length > 0 ? <WaitingMenu projects={waiting} /> : undefined} />
      <main className="mx-auto flex max-w-5xl flex-col gap-4 p-4 min-[720px]:p-6">
        <div className="flex items-start justify-between gap-4">
          <h1 className="text-page font-semibold">Projects</h1>
          <Link to="/new" className={primaryButton}>New project</Link>
        </div>
        {failed && <NoticeBox tone="error">Could not load the projects.</NoticeBox>}
        {projects?.length === 0 && <p className="text-muted">No projects yet.</p>}
        {isHost && (failed || projects?.length === 0) && (  // Settings is inside a project, and there is none to open
          <Link to="/settings/access" className="self-start text-indigo hover:underline">Host and access</Link>
        )}
        {(loading || total > 0) && (
          <>
            <Card as="section" aria-labelledby="all-projects" aria-busy={loading}>
              <h2 id="all-projects" className="sr-only">All projects</h2>
              <ProjectsToolbar counts={loading ? null : counts} filters={filters} searchRef={searchRef} />
              {loading || shown.length > 0 ? (
                <ProjectsTable
                  projects={loading ? null : paged.rows}
                  query={q}
                  canDelete={hostActions}
                  onDelete={setDeleting}
                  sort={sort}
                  dir={dir}
                  onSort={(key) => filters.set(key === sort ? { dir: dir === 'asc' ? 'desc' : 'asc' } : { sort: key })}
                />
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
              {shown.length > 0 && (
                <Pager
                  paged={paged}
                  count={shown.length}
                  size={size}
                  onPage={filters.setPage}
                  onSize={(next) => {
                    setSize(next)
                    filters.setPage(1)
                  }}
                />
              )}
            </Card>
            {!loading && !hostActions && <NoticeBox onPage>Deleting a project works only on the machine that runs the server. {LAN_HINT}</NoticeBox>}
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
