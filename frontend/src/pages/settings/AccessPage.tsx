import type { JSX } from 'react'
import { useParams } from 'react-router'
import { HostAccessSection } from '../../components/settings/HostAccessSection'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useSettingsData } from '../../components/settings/useSettingsData'

export function AccessPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const { setDirty } = useSettings()

  return (
    <SectionPage
      title="Host and access"
      failed={failed}
    >
      {data && <HostAccessSection host={data.settings.host} onDirtyChange={setDirty} />}
    </SectionPage>
  )
}
