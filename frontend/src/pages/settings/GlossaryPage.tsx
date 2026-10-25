import { useCallback, type JSX } from 'react'
import { useParams } from 'react-router'
import { Card } from '../../components/common/Card'
import { GlossaryEditor } from '../../components/settings/GlossaryEditor'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useSettingsData } from '../../components/settings/useSettingsData'

export function GlossaryPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const { setDirty, setCount } = useSettings()
  const onCountChange = useCallback((n: number) => setCount('glossary', n), [setCount])

  return (
    <SectionPage
      title="Glossary"
      help="Characters and terms apply to chunks sent from now on. Lines already drafted keep their text until you draft them again."
      failed={failed}
    >
      {data && (
        <Card className="px-5 py-4">
          <GlossaryEditor slug={slug} onDirtyChange={setDirty} onCountChange={onCountChange} />
        </Card>
      )}
    </SectionPage>
  )
}
