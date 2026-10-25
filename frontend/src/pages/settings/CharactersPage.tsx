import type { JSX } from 'react'
import { useParams } from 'react-router'
import { CharactersSection } from '../../components/settings/CharactersSection'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettingsData } from '../../components/settings/useSettingsData'

export function CharactersPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)

  return (
    <SectionPage
      title="Characters"
      help="Characters and terms apply to chunks sent from now on. Lines already drafted keep their text until you draft them again."
      scroll={false}
      failed={failed}
    >
      {data && <CharactersSection slug={slug} vndbId={data.project.vndb_id} />}
    </SectionPage>
  )
}
