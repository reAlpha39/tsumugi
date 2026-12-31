import type { PrepareJob, ReferenceState } from '../../types'
import type { ReferenceView } from './referenceUrl'
import { isLive } from './runLine'

/** The job a page's pill shows: what is working on that page now, and on Reference itself else the last run. */
export function activityOf(view: Exclude<ReferenceView, 'routes'>, state: ReferenceState): { job: PrepareJob | null; isAudit: boolean } | null {
  // An audit adds glossary entries by itself, so Glossary shows it too.
  if (view !== 'characters' && view !== 'style-guide' && isLive(state.audit_job)) return { job: state.audit_job, isAudit: true }
  if (view === 'home' || (view !== 'audit' && isLive(state.job))) return { job: state.job, isAudit: false }
  return null
}
