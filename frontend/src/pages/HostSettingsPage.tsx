import { useEffect, useState, type JSX } from 'react'
import { Link } from 'react-router'
import { NoticeBox } from '../components/common/NoticeBox'
import { AppHeader } from '../components/layout/AppHeader'
import { usePageTitle } from '../components/layout/usePageTitle'
import { HostAccessSection } from '../components/settings/HostAccessSection'
import { getSettings } from '../services/api'
import type { HostSettings } from '../types'

/** Host and access outside a project: Settings lives in one, and a workspace may have none to open it from. */
export function HostSettingsPage(): JSX.Element {
  usePageTitle('Host and access')
  const [host, setHost] = useState<HostSettings | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let current = true
    getSettings().then(
      (settings) => current && setHost(settings.host),
      () => current && setFailed(true),
    )
    return () => {
      current = false
    }
  }, [])

  return (
    <>
      <AppHeader />
      <main className="mx-auto flex max-w-[880px] flex-col gap-4 p-4 min-[720px]:p-6">
        <nav aria-label="Breadcrumb" className="text-meta text-muted">
          <Link to="/" className="text-indigo hover:underline">Projects</Link>
          {' / '}
          <span>Host and access</span>
        </nav>
        <h1 className="text-page font-semibold">Host and access</h1>
        {failed && <NoticeBox tone="error">Could not load the settings.</NoticeBox>}
        {host && <HostAccessSection host={host} />}
      </main>
    </>
  )
}
