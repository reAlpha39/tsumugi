import { useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { PartCard } from '../../components/settings/PartCard'
import { PipelineStages } from '../../components/settings/PipelineStages'
import { RunnerEditor } from '../../components/settings/RunnerEditor'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettingsData, type SettingsData } from '../../components/settings/useSettingsData'
import type { RunnerView } from '../../types'

function PipelineSection({ slug, data }: { slug: string; data: SettingsData }) {
  const [runners, setRunners] = useState<RunnerView[]>(data.settings.runners)

  return (
    <PartCard title="Pipeline">
      <div className="flex flex-col gap-6">
        <PipelineStages slug={slug} stageRunners={data.project.stage_runners} runners={runners} />
        <RunnerEditor runners={runners} onSaved={setRunners} />
      </div>
    </PartCard>
  )
}

export function PipelinePage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)

  return (
    <SectionPage
      title="Pipeline and runners"
      help="Each stage uses one runner. Lines that come through clean are accepted automatically. Every stage explains non-obvious choices in a short note."
      failed={failed}
    >
      {data && <PipelineSection slug={slug} data={data} />}
    </SectionPage>
  )
}
