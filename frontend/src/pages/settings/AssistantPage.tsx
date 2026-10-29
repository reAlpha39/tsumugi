import { useEffect, useState, type JSX } from 'react'
import { Card } from '../../components/common/Card'
import { AssistantSettingsForm } from '../../components/settings/AssistantSettingsForm'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { getAssistantSettings, getSettings } from '../../services/api'
import type { AssistantSettingsOut, RunnerView } from '../../types'

export function AssistantPage(): JSX.Element {
  const { setDirty } = useSettings()
  const [data, setData] = useState<{ value: AssistantSettingsOut; runners: RunnerView[] } | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let current = true
    Promise.all([getAssistantSettings(), getSettings()]).then(
      ([value, settings]) => {
        if (current) setData({ value, runners: settings.runners })
      },
      () => {
        if (current) setFailed(true)
      },
    )
    return () => {
      current = false
    }
  }, [])

  return (
    <SectionPage
      title="Assistant"
      help="A chat that reads this project and acts on it through the app's own screens. These settings apply to every project."
      failed={failed}
    >
      {data && (
        <Card className="px-5 py-4">
          <AssistantSettingsForm
            value={data.value}
            runners={data.runners}
            onSaved={(value) => setData({ ...data, value })}
            onDirtyChange={setDirty}
          />
        </Card>
      )}
    </SectionPage>
  )
}
