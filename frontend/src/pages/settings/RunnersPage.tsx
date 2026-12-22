import { useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { CliRunners } from '../../components/settings/CliRunners'
import { RunnerEditor } from '../../components/settings/RunnerEditor'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useSettingsData, type SettingsData } from '../../components/settings/useSettingsData'

function RunnersSection({ data, onDirtyChange }: { data: SettingsData; onDirtyChange: (dirty: boolean) => void }) {
  const [runners, setRunners] = useState(data.settings.runners)
  return (
    <>
      <RunnerEditor
        runners={runners}
        onSaved={setRunners}
        stageRunners={data.project.stage_runners}
        onDirtyChange={onDirtyChange}
      />
      <CliRunners agent={data.settings.cli_custom_agent ?? {}} guard={data.settings.cli_content_guard ?? {}} />
    </>
  )
}

/** The app-wide runners. "Used by" reads the open project's stage slots only. */
export function RunnersPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const { setDirty } = useSettings()

  return (
    <SectionPage title="Runners" failed={failed}>
      {data && <RunnersSection data={data} onDirtyChange={setDirty} />}
    </SectionPage>
  )
}
