import { useEffect, useState } from 'react'
import { ActivityLog, type LogView } from '../components/run/ActivityLog'
import { PipelineStrip } from '../components/run/PipelineStrip'
import { RunHeader } from '../components/run/RunHeader'
import { RunSidebar } from '../components/run/RunSidebar'
import { SetupNote } from '../components/run/SetupNote'
import { useRunStream } from '../components/run/useRunStream'
import { getProject } from '../services/api'
import type { Progress } from '../types'

/** The project's home screen: the latest run, its live agent activity and its totals. */
export function RunPage({ slug }: { slug: string }) {
  const run = useRunStream(slug)
  const [view, setView] = useState<LogView>('decisions')
  const [progress, setProgress] = useState<Progress | null>(null)
  const [pendingProposals, setPendingProposals] = useState(0)
  const status = run.job?.status
  const finishedAt = run.job?.finished_at

  // The accepted and needs-you totals are project-wide, so they are read again whenever the run changes state.
  useEffect(() => {
    let current = true
    getProject(slug).then(
      (project) => {
        if (!current) return
        setProgress(project.progress)
        setPendingProposals(project.pending_proposals ?? 0)
      },
      () => {}, // a failed refresh keeps the last totals; ProjectShell reports an unreachable project
    )
    return () => {
      current = false
    }
  }, [slug, status, finishedAt])

  if (run.failed) return <p className="p-6 text-crimson">Could not load the run.</p>
  if (!run.loaded) return null
  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5">
      <RunHeader job={run.job} onStart={run.start} onPause={run.pause} onResume={run.resume} onStop={run.stop} />
      <SetupNote slug={slug} pending={pendingProposals} />
      <PipelineStrip job={run.job} progress={progress} />
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_340px] grid-rows-[minmax(0,1fr)] gap-3">
        <ActivityLog
          events={run.events}
          view={view}
          onViewChange={setView}
          running={run.job?.status === 'running'}
        />
        <RunSidebar job={run.job} progress={progress} />
      </div>
    </div>
  )
}
