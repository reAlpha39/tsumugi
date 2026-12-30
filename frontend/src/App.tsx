import { startTransition, useEffect, useState, type ComponentType } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router'
import { ProjectShell } from './components/layout/ProjectShell'
import { HostActionsContext, IsHostContext } from './context'
import { settingsRoute } from './pages/settings/settingsRoute'
import { dropPrimedProject, primeProjectFromUrl } from './services/projectPrefetch'
import { bootstrapSession, OPEN_LINK_MESSAGE, type Session } from './services/session'
import { lazyPage } from './components/common/lazyPage'
import { NoticeBox } from './components/common/NoticeBox'
import { Toaster } from './components/common/Toaster'

// The addresses are those of the routes below; Overview also loads on Projects, where it is the next page.
const AllLinesPage = lazyPage(() => import('./pages/AllLinesPage').then((m) => m.AllLinesPage), '/p/:slug/lines')
const LogsPage = lazyPage(() => import('./pages/LogsPage').then((m) => m.LogsPage), '/p/:slug/logs')
const OverviewPage = lazyPage(() => import('./pages/OverviewPage').then((m) => m.OverviewPage), '/', '/p/:slug', '/p/:slug/overview')
const PatchPage = lazyPage(() => import('./pages/PatchPage').then((m) => m.PatchPage), '/p/:slug/patch')
const ProjectsPage = lazyPage(() => import('./pages/ProjectsPage').then((m) => m.ProjectsPage), '/')
const RunPage = lazyPage(() => import('./pages/RunPage').then((m) => m.RunPage), '/p/:slug/pipeline')
const HostSettingsPage = lazyPage(() => import('./pages/HostSettingsPage').then((m) => m.HostSettingsPage), '/settings/access')
const NewProjectPage = lazyPage(() => import('./pages/NewProjectPage').then((m) => m.NewProjectPage), '/new')
const NeedsYouPage = lazyPage(() => import('./pages/NeedsYouPage').then((m) => m.NeedsYouPage), '/p/:slug/triage')
const ReferencePage = lazyPage(() => import('./pages/ReferencePage').then((m) => m.ReferencePage), '/p/:slug/reference')
const SpotCheckPage = lazyPage(() => import('./pages/SpotCheckPage').then((m) => m.SpotCheckPage), '/p/:slug/spot-check')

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
    // A transition: a page whose code is still on the way is waited for, with no placeholder first (see lazyPage).
    bootstrapSession().then((answer) => startTransition(() => setSession(answer)), () => setFailed(true))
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
