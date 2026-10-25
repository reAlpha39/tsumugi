import { useContext, type JSX } from 'react'
import { useParams } from 'react-router'
import { Card } from '../../components/common/Card'
import { HostAccess } from '../../components/settings/HostAccess'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { IsHostContext } from '../../context'

export function AccessPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const isHost = useContext(IsHostContext)
  const { data, failed } = useSettingsData(slug)
  const { setDirty } = useSettings()

  return (
    <SectionPage
      title="Host and access"
      help="Where the server listens, the tools it runs, and the access token."
      failed={failed}
    >
      {data && (
        <Card className="px-5 py-4">
          {isHost ? (
            <HostAccess host={data.settings.host} onDirtyChange={setDirty} />
          ) : (
            <p className="text-muted">Host settings and the access token can be changed only on the machine that runs the server.</p>
          )}
        </Card>
      )}
    </SectionPage>
  )
}
