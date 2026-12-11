import { useEffect, useState, type ComponentType } from 'react'
import { Navigate, Route, Routes, useParams } from 'react-router'
import { ProjectShell } from './components/layout/ProjectShell'
import { HostActionsContext, IsHostContext } from './context'
import { AllLinesPage } from './pages/AllLinesPage'
import { LogsPage } from './pages/LogsPage'
import { OverviewPage } from './pages/OverviewPage'
import { PatchPage } from './pages/PatchPage'
import { ProjectsPage } from './pages/ProjectsPage'
import { RunPage } from './pages/RunPage'
import { NewProjectPage } from './pages/NewProjectPage'
import { NeedsYouPage } from './pages/NeedsYouPage'
import { ReferencePage } from './pages/ReferencePage'
import { SpotCheckPage } from './pages/SpotCheckPage'
import { settingsRoute } from './pages/settings/settingsRoute'
import { dropPrimedProject, primeProjectFromUrl } from './services/projectPrefetch'
import { bootstrapSession, OPEN_LINK_MESSAGE, type Session } from './services/session'

/** Renders a page with the project slug from the URL. Every page component takes `{slug}`. */
export function WithSlug({ page: Page }: { page: ComponentType<{ slug: string }> }) {
  const { slug = '' } = useParams()
  return <Page slug={slug} />
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    primeProjectFromUrl(location.pathname, location.search) // before bootstrapSession strips ?token=
    bootstrapSession().then(setSession, () => setFailed(true))
  }, [])

  // Runs after the shell's own first effect (children's effects run first), so a read it did not take is dropped.
  useEffect(() => {
    if (session) dropPrimedProject()
  }, [session])

  if (failed) return <p className="p-6 text-body text-crimson">Could not reach the server.</p>
  if (!session) return null
  if (!session.ok) {
    return <p className="p-6 text-body">{OPEN_LINK_MESSAGE}</p>
  }
  return (
    <IsHostContext.Provider value={session.isHost}>
      <HostActionsContext.Provider value={session.hostActions}>
      <Routes>
        <Route path="/" element={<ProjectsPage />} />
        <Route path="/new" element={<NewProjectPage />} />
        <Route path="/p/:slug" element={<ProjectShell />}>
          <Route index element={<Navigate to="overview" replace />} />
          <Route path="overview" element={<WithSlug page={OverviewPage} />} />
          <Route path="pipeline" element={<WithSlug page={RunPage} />} />
          <Route path="triage" element={<WithSlug page={NeedsYouPage} />} />
          <Route path="spot-check" element={<WithSlug page={SpotCheckPage} />} />
          <Route path="reference" element={<WithSlug page={ReferencePage} />} />
          <Route path="lines" element={<WithSlug page={AllLinesPage} />} />
          <Route path="patch" element={<WithSlug page={PatchPage} />} />
          <Route path="logs" element={<WithSlug page={LogsPage} />} />
          {settingsRoute}
        </Route>
      </Routes>
      </HostActionsContext.Provider>
    </IsHostContext.Provider>
  )
}
