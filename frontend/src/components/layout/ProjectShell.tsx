import { useCallback, useEffect, useState } from 'react'
import { Outlet, useLocation, useParams } from 'react-router'
import type { ShellContext } from '../../context'
import { ApiError, getProject } from '../../services/api'
import { OPEN_LINK_MESSAGE } from '../../services/session'
import type { ProjectOut } from '../../types'
import { NavRail } from './NavRail'

/**
 * The nav rail plus the page. The project is read again on every navigation, and whenever a page calls `refresh()`
 * through the Outlet context, so the Needs you count stays current.
 */
export function ProjectShell() {
  const { slug = '' } = useParams()
  const { pathname } = useLocation()
  const [project, setProject] = useState<ProjectOut | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [reads, setReads] = useState(0)
  const refresh = useCallback(() => setReads((n) => n + 1), [])

  useEffect(() => {
    let current = true
    getProject(slug)
      .then((loaded) => {
        if (!current) return
        setProject(loaded)
        setError(null)
      })
      .catch((err: unknown) => {
        if (current) setError(err instanceof Error ? err : new Error('Could not load the project.'))
      })
    return () => {
      current = false
    }
  }, [slug, pathname, reads])

  // A failed read keeps the project already on screen; the error is shown only when there is none.
  if (!project || project.id !== slug) {
    if (error instanceof ApiError && error.status === 401) return <p className="p-6 text-body">{OPEN_LINK_MESSAGE}</p>
    if (!error) return null
    const missing = error instanceof ApiError && error.status === 404
    return <p className="p-6 text-body text-crimson">{missing ? 'Project not found.' : 'Could not load the project.'}</p>
  }
  const context: ShellContext = { refresh }
  return (
    <div className="flex h-screen">
      <NavRail slug={slug} project={project} />
      <main className="min-w-0 flex-1 overflow-auto">
        <Outlet context={context} />
      </main>
    </div>
  )
}
