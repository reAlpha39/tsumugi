import type { JSX } from 'react'
import { useParams } from 'react-router'
import { PipelineStages } from '../../components/settings/PipelineStages'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettingsData } from '../../components/settings/useSettingsData'

export function PipelinePage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)

  return (
    <SectionPage title="Pipeline" failed={failed}>
      {data && (
        <PipelineStages
          slug={slug}
          stageRunners={data.project.stage_runners}
          standaloneHonorifics={data.project.fluency_guard_standalone_honorifics}
          checkRereviewRestores={data.project.check_rereview_restores}
          escalateGroupSize={data.project.escalate_group_size}
          quotaAction={data.project.quota_action}
          quotaMaxWaitMin={data.project.quota_max_wait_min}
          routeReview={data.project.route_review}
          routeExplicit={data.project.route_explicit}
          contentGuard={data.settings.cli_content_guard}
          routeCount={data.project.routes.length}
          runners={data.settings.runners}
        />
      )}
    </SectionPage>
  )
}
