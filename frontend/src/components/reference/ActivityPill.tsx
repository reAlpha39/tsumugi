import type { JSX } from 'react'
import { Link } from 'react-router'
import type { ReferenceState } from '../../types'
import { formatRun } from '../logs/format'
import { runLook } from '../run/runLook'
import { LiveTime, StatePill } from '../run/RunState'
import { activityOf } from './activity'
import { referencePath, type ReferenceView } from './referenceUrl'
import { isLive } from './runLine'

/** What works on a page now, with its time. Everywhere but on Reference it leads there, where Stop is. */
export function ActivityPill({ slug, view, state }: { slug: string; view: Exclude<ReferenceView, 'routes'>; state: ReferenceState | null }): JSX.Element | null {
  const activity = state && activityOf(view, state)
  if (!activity) return null
  const { job, isAudit } = activity
  const look = runLook(job)
  const pill = <StatePill look={isAudit && look.word === 'Running' ? { ...look, word: 'Auditing' } : look} />
  return (
    <>
      {view === 'home' ? pill : <Link to={referencePath(slug, 'home')} title="Open Reference" className="rounded-full">{pill}</Link>}
      {job?.started_at && (isLive(job)
        ? <LiveTime begun={job.started_at} className="text-muted" />
        : <span className="text-muted">{formatRun(job)}</span>)}
    </>
  )
}
