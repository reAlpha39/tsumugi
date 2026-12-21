import { useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { CliRunners } from '../../components/settings/CliRunners'
import { PipelineStages } from '../../components/settings/PipelineStages'
import { RunnerEditor } from '../../components/settings/RunnerEditor'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useSettingsData, type SettingsData } from '../../components/settings/useSettingsData'
import type { RunnerView } from '../../types'

function PipelineSection({
  slug,
  data,
  onDirtyChange,
}: {
  slug: string
  data: SettingsData
  onDirtyChange?: (dirty: boolean) => void
}) {
  const [runners, setRunners] = useState<RunnerView[]>(data.settings.runners)
  const [stageRunners, setStageRunners] = useState<Record<string, string>>(data.project.stage_runners)

  return (
    <div className="flex flex-col gap-6">
      <PipelineStages
        slug={slug}
        stageRunners={data.project.stage_runners}
        standaloneHonorifics={data.project.fluency_guard_standalone_honorifics}
        checkRereviewRestores={data.project.check_rereview_restores}
        escalateGroupSize={data.project.escalate_group_size}
        quotaAction={data.project.quota_action}
        quotaMaxWaitMin={data.project.quota_max_wait_min}
        runners={runners}
        onChanged={setStageRunners}
      />
      <RunnerEditor
        runners={runners}
        onSaved={setRunners}
        stageRunners={stageRunners}
        onDirtyChange={onDirtyChange}
      />
      <CliRunners agent={data.settings.cli_custom_agent ?? {}} guard={data.settings.cli_content_guard ?? {}} />
    </div>
  )
}

export function PipelinePage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const { setDirty } = useSettings()

  return (
    <SectionPage
      title="Pipeline and runners"
      failed={failed}
    >
      {data && <PipelineSection slug={slug} data={data} onDirtyChange={setDirty} />}
    </SectionPage>
  )
}

