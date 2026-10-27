import { useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { PartCard } from '../../components/settings/PartCard'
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
  const [draftRunner, setDraftRunner] = useState<string | undefined>(data.project.stage_runners.draft)

  return (
    <div className="flex flex-col gap-6">
      <PartCard title="Pipeline">
        <PipelineStages
          slug={slug}
          stageRunners={data.project.stage_runners}
          standaloneHonorifics={data.project.fluency_guard_standalone_honorifics}
          runners={runners}
          onChanged={(stageRunners) => setDraftRunner(stageRunners.draft)}
        />
      </PartCard>
      <RunnerEditor
        runners={runners}
        onSaved={setRunners}
        usedByDraft={draftRunner}
        onDirtyChange={onDirtyChange}
      />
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
      help="Each stage uses one runner. Lines that come through clean are accepted automatically; with a Review runner set, only after review, and with a Fluency runner set, only after polish. Every stage explains non-obvious choices in a short note."
      failed={failed}
    >
      {data && <PipelineSection slug={slug} data={data} onDirtyChange={setDirty} />}
    </SectionPage>
  )
}

