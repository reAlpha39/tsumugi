import { useContext, type JSX } from 'react'
import { useParams } from 'react-router'
import { HostAccess } from '../../components/settings/HostAccess'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { IsHostContext } from '../../context'
import { NoticeBox } from '../../components/common/NoticeBox'

export function AccessPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const isHost = useContext(IsHostContext)
  const { data, failed } = useSettingsData(slug)
  const { setDirty } = useSettings()

  return (
    <SectionPage
      title="Host and access"
      failed={failed}
    >
      {data && (isHost ? (
        <HostAccess host={data.settings.host} onDirtyChange={setDirty} />
      ) : (
        <NoticeBox onPage>Host settings and the access token can be changed only on the machine that runs the server.</NoticeBox>
      ))}
    </SectionPage>
  )
}
