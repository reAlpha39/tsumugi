import { useContext, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { EngineContext, HostActionsContext, extractsByJob } from '../../context'
import type { ProjectOut } from '../../types'
import { Card } from '../common/Card'
import { NoticeBox } from '../common/NoticeBox'
import { LAN_HINT } from '../common/hostActions'
import { GetScriptsPanel } from './GetScriptsPanel'
import { ImportOutcome } from './ImportOutcome'
import { ImportPanel } from './ImportPanel'
import { NewProjectForm } from './NewProjectForm'
import { StepThread, type StepState } from './StepThread'
import { ENGINE_LABELS } from './projectList'

type Outcome = 'waiting' | 'imported' | 'failed'

const STEP_2_STATE: Record<Outcome, StepState> = { waiting: 'active', imported: 'done', failed: 'failed' }

/** The body of the new-project page: create the project, get its raw scripts, then open it. It never navigates by itself. */
export function NewProjectFlow() {
  const hostActions = useContext(HostActionsContext)
  const navigate = useNavigate()
  const [project, setProject] = useState<ProjectOut | null>(null)
  const [outcome, setOutcome] = useState<Outcome>('waiting')
  const step2Ref = useRef<HTMLHeadingElement>(null)

  // The form goes away on Create; keep the keyboard place by moving to the next step.
  useEffect(() => {
    if (project) step2Ref.current?.focus()
  }, [project])

  if (!hostActions) {
    return <NoticeBox onPage>Creating projects works only on the PC running Game Translator. {LAN_HINT}</NoticeBox>
  }

  const byJob = project ? extractsByJob(project.engine) || (project.engine === 'kirikiri' && !project.extracted_dir) : false
  const onImported = () => setOutcome('imported')
  // A failure never takes back an import: a later way that fails leaves step 3 as it is.
  const onFailed = () => setOutcome((now) => (now === 'imported' ? now : 'failed'))

  return (
    <StepThread
      steps={[
        {
          title: 'Point at the game',
          state: project ? 'done' : 'active',
          children: project ? (
            <p className="flex flex-wrap gap-x-4 text-muted">
              <span className="font-medium text-ink">{project.title}</span>
              <span>{ENGINE_LABELS[project.engine] ?? project.engine}</span>
              <span>{project.game_path}</span>
              <Link className="text-indigo" to={`/p/${project.id}/settings/game`}>Edit game paths</Link>
            </p>
          ) : (
            <NewProjectForm onCreated={setProject} />
          ),
        },
        {
          title: 'Get the raw scripts',
          headingRef: step2Ref,
          state: project ? STEP_2_STATE[outcome] : 'future',
          children: !project ? (
            <p className="text-muted">Starts once the project exists. The raw scripts are read and split into lines.</p>
          ) : (
            <Card className="p-4">
              {byJob ? (
                // This page is outside the project shell, so the panel is told the engine here.
                <EngineContext.Provider value={project.engine}>
                  <GetScriptsPanel slug={project.id} autoStart onImported={onImported} onFailed={onFailed} />
                </EngineContext.Provider>
              ) : (
                <ImportPanel slug={project.id} autoStart onImported={onImported} onFailed={onFailed} />
              )}
            </Card>
          ),
        },
        {
          title: 'Open the project',
          state: outcome === 'imported' ? 'active' : 'future',
          children: <ImportOutcome project={project} state={outcome} onDeleted={() => navigate('/')} />,
        },
      ]}
    />
  )
}
