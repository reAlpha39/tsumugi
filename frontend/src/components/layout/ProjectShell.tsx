import { Suspense, useCallback, useEffect, useState } from 'react'
import { Outlet, useLocation, useParams } from 'react-router'
import { EngineContext, type ShellContext } from '../../context'
import { ApiError, getProject } from '../../services/api'
import { takePrimedProject } from '../../services/projectPrefetch'
import { OPEN_LINK_MESSAGE } from '../../services/session'
import type { ProjectOut } from '../../types'
import { AssistantPanel } from '../assistant/AssistantPanel'
import { AssistantProvider } from '../assistant/AssistantProvider'
import { useAssistantChanges } from '../assistant/assistantContext'
import { NavRail } from './NavRail'
import { NoticeBox } from '../common/NoticeBox'

/** Reads the project again (the rail's counts) after the assistant changes project data. */
function RefreshOnAssistantChange({ refresh }: { refresh: () => void }) {
  useAssistantChanges(refresh)
  return null
}

/**
 * The nav rail plus the page. The project is read again on every navigation, and whenever a page calls `refresh()`
 * through the Outlet context, so the Triage count stays current.
 */
export function ProjectShell() {
  const { slug = '' } = useParams()
  const { pathname } = useLocation()
  const [project, setProject] = useState<ProjectOut | null>(null)
  const [failure, setFailure] = useState<{ slug: string; error: Error } | null>(null)
  const error = failure?.slug === slug ? failure.error : null // another project's error is not this one's
  const [reads, setReads] = useState(0)
  const refresh = useCallback(() => setReads((n) => n + 1), [])

  useEffect(() => {
    let current = true
    const read = takePrimedProject(slug) ?? getProject(slug) // the first read may already be on the wire
    read
      .then((loaded) => {
        if (!current) return
        setProject(loaded)
        setFailure(null)
      })
      .catch((err: unknown) => {
        if (current) setFailure({ slug, error: err instanceof Error ? err : new Error('Could not load the project.') })
      })
    return () => {
      current = false
    }
  }, [slug, pathname, reads])

  // A 401 always wins: the session is gone (the server restarted), so what is on screen is no longer usable.
  if (error instanceof ApiError && error.status === 401) return <div className="p-6"><NoticeBox onPage>{OPEN_LINK_MESSAGE}</NoticeBox></div>
  // Any other failed read keeps the project already on screen; its error is shown only when there is none.
  if (!project || project.id !== slug) {
    if (!error) return null
    const missing = error instanceof ApiError && error.status === 404
    return <div className="p-6"><NoticeBox tone="error">{missing ? 'Project not found.' : 'Could not load the project.'}</NoticeBox></div>
  }
  const context: ShellContext = { refresh }
  return (
    <AssistantProvider slug={slug}>
      <EngineContext.Provider value={project.engine}>
        <RefreshOnAssistantChange refresh={refresh} />
        <div className="flex h-dvh max-[720px]:flex-col">
          <NavRail slug={slug} project={project} />
          <main className="min-w-0 flex-1 overflow-auto bg-paper">
            <Suspense>
              <Outlet context={context} />
            </Suspense>
          </main>
          <AssistantPanel key={slug} slug={slug} />
        </div>
      </EngineContext.Provider>
    </AssistantProvider>
  )
}
