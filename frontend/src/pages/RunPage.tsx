import { useEffect, useRef, useState } from 'react'
import { useAssistantFocus } from '../components/assistant/assistantContext'
import { ActivityLog, type LogView } from '../components/run/ActivityLog'
import { PipelineStrip } from '../components/run/PipelineStrip'
import { RunHeader } from '../components/run/RunHeader'
import { RunSidebar } from '../components/run/RunSidebar'
import { RunStatus } from '../components/run/RunStatus'
import { RunViewSwitch, type RunView } from '../components/run/RunViewSwitch'
import { SetupNote } from '../components/run/SetupNote'
import { useRunStream } from '../components/run/useRunStream'
import { RUN_POLL_MS, useShellRefresh } from '../context'
import { getProject } from '../services/api'
import type { Progress, ProjectOut } from '../types'
import { NoticeBox } from '../components/common/NoticeBox'

/** Whether the project names a runner for the stage (a blank name counts as none). */
function hasRunner(project: ProjectOut, stage: string): boolean {
  const runner = project.stage_runners?.[stage]
  return typeof runner === 'string' && runner.trim().length > 0
}

/** The project's home screen: the latest run, its live agent activity and its totals. */
export function RunPage({ slug }: { slug: string }) {
  const run = useRunStream(slug)
  const [view, setView] = useState<LogView>('decisions')
  const [runView, setRunView] = useState<RunView>('log') // the phone's Live log / This run switch; not remembered
  const [progress, setProgress] = useState<Progress | null>(null)
  const [pendingProposals, setPendingProposals] = useState(0)
  const [reviewReady, setReviewReady] = useState(false)
  const [fluencyReady, setFluencyReady] = useState(false)
  const [reads, setReads] = useState(0)
  const refreshShell = useShellRefresh()
  useAssistantFocus({ job_id: run.job?.id })
  const status = run.job?.status
  const finishedAt = run.job?.finished_at
  const active = status === 'queued' || status === 'running' || status === 'paused' || (status === 'cancelled' && finishedAt === null)

  // The reads started so far and the newest one applied, for this project. A read may take longer than the poll
  // interval, so a newer read being started does not cancel an older one: an answer is applied unless a read
  // started after it was applied first. A change of project drops every read of the old one.
  const reading = useRef({ slug, started: 0, applied: 0 })

  // The accepted and needs-you totals are project-wide, so they are read again whenever the run changes state
  // and, while it is active, every few seconds (the agents keep sending lines to Triage or repairing them).
  useEffect(() => {
    const ledger = reading.current
    if (ledger.slug !== slug) {
      ledger.slug = slug
      ledger.applied = ledger.started
    }
    const mine = ++ledger.started
    getProject(slug).then(
      (project) => {
        if (mine <= ledger.applied) return
        ledger.applied = mine
        setProgress(project.progress)
        setPendingProposals(project.pending_proposals ?? 0)
        setReviewReady(hasRunner(project, 'review'))
        setFluencyReady(hasRunner(project, 'fluency'))
      },
      () => {}, // a failed refresh keeps the last totals; ProjectShell reports an unreachable project
    )
  }, [slug, status, finishedAt, reads])

  // The nav rail's badge comes from the shell's read of the project, so it is asked to read on the same beat,
  // and once more when the run ends (the last tick may be seconds old).
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => {
      setReads((n) => n + 1)
      refreshShell()
    }, RUN_POLL_MS)
    return () => clearInterval(timer)
  }, [active, refreshShell])
  const wasActive = useRef(false)
  useEffect(() => {
    if (wasActive.current && !active) refreshShell()
    wasActive.current = active
  }, [active, refreshShell])

  const failed = run.events.filter((e) => e.kind === 'failed').length

  if (run.failed) return <div className="p-5 max-[720px]:p-4"><NoticeBox tone="error">Could not load the run.</NoticeBox></div>
  if (!run.loaded) return null
  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5 max-[720px]:gap-3 max-[720px]:p-4">
      <RunHeader
        job={run.job}
        reviewReady={reviewReady}
        fluencyReady={fluencyReady}
        onStart={run.start}
        onPause={run.pause}
        onResume={run.resume}
        onStop={run.stop}
      />
      <SetupNote slug={slug} pending={pendingProposals} />
      <PipelineStrip job={run.job} className="max-[720px]:hidden" />
      <RunStatus job={run.job} className="hidden max-[720px]:flex" />
      <RunViewSwitch view={runView} onChange={setRunView} failed={failed} className="hidden max-[720px]:grid" />
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_340px] grid-rows-[minmax(0,1fr)] gap-3 max-[720px]:flex max-[720px]:flex-col">
        <ActivityLog
          events={run.events}
          loading={!run.historyLoaded}
          view={view}
          onViewChange={setView}
          running={run.job?.status === 'running'}
          slug={slug}
          shown={runView === 'log'}
          className={runView === 'run' ? 'max-[720px]:hidden' : undefined}
        />
        <RunSidebar
          job={run.job}
          progress={progress}
          className={runView === 'log' ? 'max-[720px]:hidden max-[720px]:flex-1' : 'max-[720px]:flex-1'}
        />
      </div>
    </div>
  )
}
