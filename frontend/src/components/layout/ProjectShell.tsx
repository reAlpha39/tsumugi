import { useEffect, useState } from 'react'
import { Outlet, useLocation, useParams } from 'react-router'
import { ApiError, getProject } from '../../services/api'
import type { ProjectOut } from '../../types'
import { NavRail } from './NavRail'

/** The nav rail plus the page. The project is read again on every navigation, so the Needs you count stays current. */
export function ProjectShell() {
  const { slug = '' } = useParams()
  const { pathname } = useLocation()
  const [project, setProject] = useState<ProjectOut | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let current = true
    getProject(slug)
      .then((loaded) => {
        if (!current) return
        setProject(loaded)
        setError(null)
      })
      .catch((err: unknown) => {
        if (!current) return
        setError(err instanceof ApiError && err.status === 404 ? 'Project not found.' : 'Could not load the project.')
      })
    return () => {
      current = false
    }
  }, [slug, pathname])

  if (error) return <p className="p-6 text-body text-crimson">{error}</p>
  if (!project || project.id !== slug) return null
  return (
    <div className="flex h-screen">
      <NavRail slug={slug} project={project} />
      <main className="min-w-0 flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  )
}
