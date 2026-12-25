import { useEffect, useState, type ComponentType } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router'
import { ProjectShell } from './components/layout/ProjectShell'
import { HostActionsContext, IsHostContext } from './context'
import { AllLinesPage } from './pages/AllLinesPage'
import { LogsPage } from './pages/LogsPage'
import { OverviewPage } from './pages/OverviewPage'
import { PatchPage } from './pages/PatchPage'
import { ProjectsPage } from './pages/ProjectsPage'
import { RunPage } from './pages/RunPage'
import { HostSettingsPage } from './pages/HostSettingsPage'
import { NewProjectPage } from './pages/NewProjectPage'
import { NeedsYouPage } from './pages/NeedsYouPage'
import { ReferencePage } from './pages/ReferencePage'
import { SpotCheckPage } from './pages/SpotCheckPage'
import { settingsRoute } from './pages/settings/settingsRoute'
import { dropPrimedProject, primeProjectFromUrl } from './services/projectPrefetch'
import { bootstrapSession, OPEN_LINK_MESSAGE, type Session } from './services/session'
import { NoticeBox } from './components/common/NoticeBox'
import { Toaster } from './components/common/Toaster'

/** Renders a page with the project slug from the URL. Every page component takes `{slug}`. */
export function WithSlug({ page: Page }: { page: ComponentType<{ slug: string }> }) {
  const { slug = '' } = useParams()
  return <Page slug={slug} />
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [failed, setFailed] = useState(false)

  const navigate = useNavigate()
  const routerSearch = useLocation().search

  useEffect(() => {
    primeProjectFromUrl(location.pathname, location.search) // before bootstrapSession strips ?token=
    bootstrapSession().then(setSession, () => setFailed(true))
  }, [])

  // bootstrapSession strips ?token= with history.replaceState, which the router never sees; without this,
  // the router's next setSearchParams would put the token back in the address bar.
  useEffect(() => {
    const stripped = !new URLSearchParams(location.search).has('token')
    if ((session || failed) && stripped && new URLSearchParams(routerSearch).has('token')) {
      navigate(location.pathname + location.search + location.hash, { replace: true })
    }
  }, [session, failed, routerSearch, navigate])

  // Runs after the shell's own first effect (children's effects run first), so a read it did not take is dropped.
  useEffect(() => {
    if (session) dropPrimedProject()
  }, [session])

  if (failed) return <div className="p-6"><NoticeBox tone="error">Could not reach the server.</NoticeBox></div>
  if (!session) return null
  if (!session.ok) {
    return <div className="p-6"><NoticeBox onPage>{OPEN_LINK_MESSAGE}</NoticeBox></div>
  }
  return (
    <IsHostContext.Provider value={session.isHost}>
      <HostActionsContext.Provider value={session.hostActions}>
      <Routes>
        <Route path="/" element={<ProjectsPage />} />
        <Route path="/new" element={<NewProjectPage />} />
        <Route path="/settings/access" element={<HostSettingsPage />} />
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
      <Toaster />
      </HostActionsContext.Provider>
    </IsHostContext.Provider>
  )
}
