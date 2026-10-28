import { useEffect, useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { getPrompts } from '../../services/api'
import { PROMPT_STAGES, STAGE_LABELS, type PromptStage, type PromptStageOut } from '../../types'

export function PromptsPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const [result, setResult] = useState<{ slug: string; stages: Record<PromptStage, PromptStageOut> | null } | null>(null)
  const stages = result?.slug === slug ? result.stages : null
  const loadFailed = result?.slug === slug && !result.stages
  const [active, setActive] = useState<PromptStage>('draft')

  useEffect(() => {
    let current = true
    getPrompts(slug).then(
      (response) => { if (current) setResult({ slug, stages: response.stages }) },
      () => { if (current) setResult({ slug, stages: null }) },
    )
    return () => { current = false }
  }, [slug])

  return (
    <SectionPage title="Prompts" help="Edit the prompt each stage sends, see it for one line, and try it before saving." failed={failed || loadFailed}>
      {data && stages && <div role="tablist" aria-label="Prompt stages" className="flex items-center gap-1 border-b border-rule">
        {PROMPT_STAGES.map((stage) => <button key={stage} type="button" role="tab" aria-selected={stage === active}
          className={`flex items-center gap-2 border-b-2 px-3 py-2 text-body font-medium ${stage === active ? 'border-indigo-solid text-indigo' : 'border-transparent text-muted hover:text-ink'}`}
          onClick={() => setActive(stage)}>
          {STAGE_LABELS[stage]}
          {!stages[stage].is_default && <span aria-label="Changed from default" className="h-2 w-2 rounded-full bg-ochre" />}
        </button>)}
      </div>}
    </SectionPage>
  )
}
