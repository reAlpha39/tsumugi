import { useEffect, useRef, useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { PromptPane } from '../../components/prompts/PromptPane'
import { TryCard } from '../../components/prompts/TryCard'
import { TryTable, type TryRow } from '../../components/prompts/TryTable'
import { TemplateCard } from '../../components/prompts/TemplateCard'
import {
  afterDiscard,
  afterSave,
  columnLabel,
  current,
  initialStage,
  isDirty,
  parseLineIds,
  resetToDefault,
  withEdit,
  withTryStarted,
  type StageState,
} from '../../components/prompts/studioState'
import { detailMessage } from '../../components/common/errors'
import { useSettings } from '../../components/settings/settingsContext'
import { useReportDirty } from '../../components/settings/useDirty'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettingsData } from '../../components/settings/useSettingsData'
import {
  ApiError,
  getPrompts,
  savePrompt,
  startTry,
  getTry,
  stopTry,
  randomLines,
  getLineDetail,
} from '../../services/api'
import {
  PROMPT_STAGES,
  STAGE_LABELS,
  type PromptStage,
  type PromptStageOut,
} from '../../types'

type PerStage<T> = Partial<Record<PromptStage, T>>
interface Attempt {
  id: string | null
  cancelRequested: boolean
  stopSent: boolean
}

export function PromptsPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const [result, setResult] = useState<{
    slug: string
    stages: Record<PromptStage, PromptStageOut> | null
  } | null>(null)
  const stages = result?.slug === slug ? result.stages : null
  const loadFailed = result?.slug === slug && !result.stages
  const [states, setStates] = useState<Record<PromptStage, StageState> | null>(null)
  const [part, setPart] = useState<'system' | 'user'>('system')
  const saving = useRef(new Set<PromptStage>())
  const [errors, setErrors] = useState<PerStage<string>>({})
  const { setDirty } = useSettings()
  useReportDirty(!!states && PROMPT_STAGES.some((stage) => isDirty(states[stage])), setDirty)
  const [tryErrors, setTryErrors] = useState<PerStage<string>>({})
  const [lineIds, setLineIds] = useState<PerStage<string>>({})
  const [runners, setRunners] = useState<PerStage<string>>({})
  const [rows, setRows] = useState<PerStage<TryRow[]>>({})
  const [running, setRunning] = useState<PerStage<boolean>>({})
  const [stopping, setStopping] = useState<PerStage<boolean>>({})
  const attempts = useRef<PerStage<Attempt>>({})
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>())
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    const pending = timers.current
    const live = attempts.current
    return () => {
      alive.current = false
      pending.forEach(clearTimeout)
      pending.clear()
      // Leaving the section ends a running try: its calls would go on for minutes otherwise.
      for (const [stage, attempt] of Object.entries(live)) {
        if (!attempt.id || attempt.stopSent) continue
        attempt.stopSent = true
        stopTry(slug, stage as PromptStage, attempt.id).catch(() => undefined)
      }
    }
  }, [slug])
  const [active, setActive] = useState<PromptStage>('draft')

  useEffect(() => {
    let current = true
    getPrompts(slug).then(
      (response) => {
        if (!current) return
        setResult({ slug, stages: response.stages })
        setStates(
          Object.fromEntries(
            PROMPT_STAGES.map((stage) => [
              stage,
              initialStage({
                system: response.stages[stage].system,
                user: response.stages[stage].user,
              }),
            ]),
          ) as Record<PromptStage, StageState>,
        )
      },
      () => {
        if (current) setResult({ slug, stages: null })
      },
    )
    return () => {
      current = false
    }
  }, [slug])

  const update = (stage: PromptStage, fn: (state: StageState) => StageState) =>
    setStates((prev) => (prev ? { ...prev, [stage]: fn(prev[stage]) } : prev))

  const save = async (stage: PromptStage) => {
    if (!states || saving.current.has(stage)) return
    saving.current.add(stage)
    const { system, user } = current(states[stage])
    const sent = { system, user }
    setErrors((prev) => ({ ...prev, [stage]: undefined }))
    try {
      const response = await savePrompt(slug, stage, sent)
      setResult((prev) =>
        prev?.slug === slug && prev.stages
          ? { ...prev, stages: { ...prev.stages, [stage]: response } }
          : prev,
      )
      update(stage, (state) => {
        const edited = current(state)
        const saved = afterSave(state, { system: response.system, user: response.user })
        return edited.system === sent.system && edited.user === sent.user
          ? saved
          : { ...saved, edit: edited }
      })
    } catch (error) {
      setErrors((prev) => ({ ...prev, [stage]: detailMessage(error, 'Could not save.') }))
    } finally {
      saving.current.delete(stage)
    }
  }

  const runnerFor = (stage: PromptStage) =>
    runners[stage] ||
    data?.project.stage_runners[stage] ||
    (stage === 'autofix' ? data?.project.stage_runners.draft : '') ||
    data?.settings.runners[0]?.name ||
    ''

  const random = async (stage: PromptStage) => {
    try {
      const picked = await randomLines(slug, stage)
      if (picked.line_ids.length) {
        update(stage, (state) => ({ ...state, idsText: picked.line_ids.join(' ') }))
      }
      setTryErrors((prev) => ({
        ...prev,
        [stage]: picked.line_ids.length ? undefined : 'No lines this stage can take',
      }))
    } catch (error) {
      setTryErrors((prev) => ({
        ...prev,
        [stage]: detailMessage(error, 'Could not get random lines.'),
      }))
    }
  }

  const sendStop = async (stage: PromptStage, attempt: Attempt) => {
    if (!attempt.id || attempt.stopSent) return
    attempt.stopSent = true
    try {
      await stopTry(slug, stage, attempt.id)
    } catch (error) {
      attempt.stopSent = false
      attempt.cancelRequested = false
      setStopping((prev) => ({ ...prev, [stage]: false }))
      setTryErrors((prev) => ({ ...prev, [stage]: detailMessage(error, 'Could not stop try.') }))
    }
  }

  // A try that never started leaves nothing to show: not its columns, not the last try's rows.
  const clearTable = (stage: PromptStage) => {
    update(stage, (value) => ({ ...value, tryId: null, columns: [], cells: [] }))
    setRows((prev) => ({ ...prev, [stage]: [] }))
  }

  const run = async (stage: PromptStage) => {
    if (!states || attempts.current[stage]) return
    const state = states[stage]
    const ids = parseLineIds(state.idsText)
    const runner = runnerFor(stage)
    if (!runner || !ids.ids.length || ids.bad.length || ids.tooMany) return
    const templates = isDirty(state) ? [state.saved, current(state)] : [state.saved]
    const attempt: Attempt = { id: null, cancelRequested: false, stopSent: false }
    attempts.current[stage] = attempt
    update(stage, (value) => withTryStarted(value, '', templates))
    setStopping((prev) => ({ ...prev, [stage]: false }))
    setRunning((prev) => ({ ...prev, [stage]: true }))
    setTryErrors((prev) => ({ ...prev, [stage]: undefined }))
    try {
      const details = await Promise.all(ids.ids.map((id) => getLineDetail(slug, id)))
      if (attempt.cancelRequested || !alive.current) {
        delete attempts.current[stage]
        if (alive.current) {
          clearTable(stage)
          setRunning((prev) => ({ ...prev, [stage]: false }))
          setStopping((prev) => ({ ...prev, [stage]: false }))
        }
        return
      }
      const started = await startTry(slug, stage, { line_ids: ids.ids, runner, templates })
      attempt.id = started.id
      if (attempt.cancelRequested || !alive.current) await sendStop(stage, attempt)
      if (!alive.current) return
      setRows((prev) => ({
        ...prev,
        [stage]: details.map(({ line }) => ({
          id: line.id,
          source: line.source,
          translation: line.translation,
        })),
      }))
      update(stage, (value) => ({ ...value, tryId: started.id }))
      let failing = false
      const poll = async () => {
        try {
          const polled = await getTry(slug, stage, started.id)
          if (!alive.current) return
          if (failing) setTryErrors((prev) => ({ ...prev, [stage]: undefined }))
          failing = false
          update(stage, (value) => {
            if (value.tryId !== started.id) return value
            const cells = polled.cells.flatMap((cell) => {
              const template = templates[cell.column]
              const column = value.columns.findIndex(
                (c) => c.system === template?.system && c.user === template?.user,
              )
              return column < 0 ? [] : [{ ...cell, column }]
            })
            return { ...value, cells }
          })
          if (polled.done) {
            setRunning((prev) => ({ ...prev, [stage]: false }))
            setStopping((prev) => ({ ...prev, [stage]: false }))
            delete attempts.current[stage]
          } else {
            schedulePoll()
          }
        } catch (error) {
          // A try the server no longer holds is gone for good; any other error may pass, so keep polling.
          const gone = error instanceof ApiError && error.status === 404
          if (gone) delete attempts.current[stage]
          if (!alive.current) return
          failing = true
          setTryErrors((prev) => ({
            ...prev,
            [stage]: detailMessage(error, 'Could not get try results.'),
          }))
          if (!gone) {
            schedulePoll()
            return
          }
          setRunning((prev) => ({ ...prev, [stage]: false }))
          setStopping((prev) => ({ ...prev, [stage]: false }))
        }
      }
      const schedulePoll = () => {
        const timer = setTimeout(() => {
          timers.current.delete(timer)
          void poll()
        }, 1000)
        timers.current.add(timer)
      }
      void poll()
    } catch (error) {
      delete attempts.current[stage]
      if (alive.current) {
        clearTable(stage)
        setRunning((prev) => ({ ...prev, [stage]: false }))
        setTryErrors((prev) => ({ ...prev, [stage]: detailMessage(error, 'Could not start try.') }))
      }
    }
  }

  const stop = (stage: PromptStage) => {
    const attempt = attempts.current[stage]
    if (!attempt || attempt.cancelRequested) return
    attempt.cancelRequested = true
    setStopping((prev) => ({ ...prev, [stage]: true }))
    void sendStop(stage, attempt)
  }

  const selectRow = (id: number) => {
    update(active, (state) => ({ ...state, selected: id }))
    setLineIds((prev) => ({ ...prev, [active]: String(id) }))
  }

  return (
    <SectionPage
      title="Prompts"
      help="Edit the prompt each stage sends, see it for one line, and try it before saving."
      failed={failed || loadFailed}
    >
      {data && stages && (
        <div role="tablist" aria-label="Prompt stages" className="flex items-center gap-1 border-b border-rule">
          {PROMPT_STAGES.map((stage) => (
            <button
              key={stage}
              type="button"
              role="tab"
              aria-selected={stage === active}
              className={`flex items-center gap-2 border-b-2 px-3 py-2 text-body font-medium ${
                stage === active
                  ? 'border-indigo-solid text-indigo'
                  : 'border-transparent text-muted hover:text-ink'
              }`}
              onClick={() => setActive(stage)}
            >
              {STAGE_LABELS[stage]}
              {!stages[stage].is_default && (
                <>
                  <span aria-hidden="true" className="h-2 w-2 rounded-full bg-ochre" />
                  <span className="sr-only">changed from default</span>
                </>
              )}
            </button>
          ))}
        </div>
      )}
      {data && stages && states && (
        <TemplateCard
          key={active}
          stage={active}
          state={states[active]}
          part={part}
          onPart={setPart}
          onEdit={(text) => update(active, (state) => withEdit(state, part, text))}
          onSave={() => void save(active)}
          onDiscard={() => update(active, afterDiscard)}
          onReset={() =>
            update(active, (state) =>
              resetToDefault(state, {
                system: stages[active].default_system,
                user: stages[active].default_user,
              }),
            )
          }
          error={errors[active] ?? null}
          variables={stages[active].variables}
        >
          <PromptPane
            slug={slug}
            stage={active}
            part={part}
            lineId={
              lineIds[active] ??
              String(states[active].selected ?? parseLineIds(states[active].idsText).ids[0] ?? '')
            }
            onLineId={(id) => setLineIds((prev) => ({ ...prev, [active]: id }))}
            saved={states[active].saved}
            edit={isDirty(states[active]) ? current(states[active]) : null}
            runner={runnerFor(active) || null}
          />
        </TemplateCard>
      )}
      {data && states && (
        <TryCard
          state={states[active]}
          runners={data.settings.runners.map((r) => r.name).sort((a, b) => a.localeCompare(b))}
          runner={runnerFor(active)}
          onRunner={(value) => setRunners((prev) => ({ ...prev, [active]: value }))}
          onIds={(value) => update(active, (state) => ({ ...state, idsText: value }))}
          onRandom={() => void random(active)}
          onRun={() => void run(active)}
          onStop={() => stop(active)}
          running={!!running[active]}
          stopping={!!stopping[active]}
          error={tryErrors[active] ?? null}
        >
          {states[active].columns.length > 0 && (
            <TryTable
              rows={rows[active] ?? []}
              cells={states[active].cells}
              columns={states[active].columns}
              labels={states[active].columns.map((_, i) => columnLabel(states[active], i))}
              selected={states[active].selected}
              onSelect={selectRow}
            />
          )}
        </TryCard>
      )}
    </SectionPage>
  )
}
