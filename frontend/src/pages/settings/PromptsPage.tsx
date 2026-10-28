import { useEffect, useRef, useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { PromptPane } from '../../components/prompts/PromptPane'
import { TemplateCard } from '../../components/prompts/TemplateCard'
import { afterDiscard, afterSave, current, initialStage, isDirty, parseLineIds, resetToDefault, withEdit, type StageState } from '../../components/prompts/studioState'
import { detailMessage } from '../../components/common/errors'
import { useSettings } from '../../components/settings/settingsContext'
import { useReportDirty } from '../../components/settings/useDirty'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { getPrompts, savePrompt } from '../../services/api'
import { PROMPT_STAGES, STAGE_LABELS, type PromptStage, type PromptStageOut } from '../../types'

export function PromptsPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const [result, setResult] = useState<{ slug: string; stages: Record<PromptStage, PromptStageOut> | null } | null>(null)
  const stages = result?.slug === slug ? result.stages : null
  const loadFailed = result?.slug === slug && !result.stages
  const [states, setStates] = useState<Record<PromptStage, StageState> | null>(null)
  const [part, setPart] = useState<'system' | 'user'>('system')
  const saving = useRef(new Set<PromptStage>())
  const [errors, setErrors] = useState<Partial<Record<PromptStage, string>>>({})
  const { setDirty } = useSettings()
  useReportDirty(!!states && PROMPT_STAGES.some(stage => isDirty(states[stage])), setDirty)
  const [lineIds, setLineIds] = useState<Partial<Record<PromptStage, string>>>({})
  const [active, setActive] = useState<PromptStage>('draft')

  useEffect(() => {
    let current = true
    getPrompts(slug).then(
      (response) => { if (current) { setResult({ slug, stages: response.stages }); setStates(Object.fromEntries(PROMPT_STAGES.map(stage => [stage, initialStage({ system: response.stages[stage].system, user: response.stages[stage].user })])) as Record<PromptStage, StageState>) } },
      () => { if (current) setResult({ slug, stages: null }) },
    )
    return () => { current = false }
  }, [slug])

  const update = (stage: PromptStage, fn: (state: StageState) => StageState) => setStates(prev => prev ? { ...prev, [stage]: fn(prev[stage]) } : prev)
  const save = async (stage: PromptStage) => {
    if (!states || saving.current.has(stage)) return
    saving.current.add(stage)
    const { system, user } = current(states[stage])
    const sent = { system, user }
    setErrors(prev => ({ ...prev, [stage]: undefined }))
    try {
      const response = await savePrompt(slug, stage, sent)
      setResult(prev => prev?.slug === slug && prev.stages ? { ...prev, stages: { ...prev.stages, [stage]: response } } : prev)
      update(stage, state => {
        const edited = current(state)
        const saved = afterSave(state, { system: response.system, user: response.user })
        return edited.system === sent.system && edited.user === sent.user ? saved : { ...saved, edit: edited }
      })
    } catch (error) { setErrors(prev => ({ ...prev, [stage]: detailMessage(error, 'Could not save.') })) }
    finally { saving.current.delete(stage) }
  }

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
      {data && stages && states && <TemplateCard key={active} stage={active} state={states[active]} part={part} onPart={setPart} onEdit={text => update(active, state => withEdit(state, part, text))} onSave={() => void save(active)} onDiscard={() => update(active, afterDiscard)} onReset={() => update(active, state => resetToDefault(state, { system: stages[active].default_system, user: stages[active].default_user }))} error={errors[active] ?? null} variables={stages[active].variables}><PromptPane slug={slug} stage={active} part={part} lineId={lineIds[active] ?? String(states[active].selected ?? parseLineIds(states[active].idsText).ids[0] ?? '')} onLineId={id => setLineIds(prev => ({ ...prev, [active]: id }))} saved={states[active].saved} edit={isDirty(states[active]) ? current(states[active]) : null} runner={data.project.stage_runners[active] || (active === 'autofix' ? data.project.stage_runners.draft : '') || data.settings.runners[0]?.name || null} /></TemplateCard>}
    </SectionPage>
  )
}
