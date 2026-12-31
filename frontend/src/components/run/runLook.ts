import { TriangleAlert, type LucideIcon } from 'lucide-react'
import type { PillTone } from '../common/Pill'

export interface RunLook {
  word: string
  tone: PillTone
  Icon?: LucideIcon
  hollow?: boolean
}

/** The run state as a shape plus a word: a coloured dot, or an icon when one says more. */
export function runLook(job: { status: string; pausing?: boolean; finished_at: string | null } | null): RunLook {
  if (!job) return { word: 'Not run yet', tone: 'neutral', hollow: true }
  switch (job.status) {
    case 'queued':
    case 'running':
      return { word: 'Running', tone: 'indigo' }
    case 'paused':
      return { word: job.pausing ? 'Pausing' : 'Paused', tone: 'ochre' }
    case 'cancelled':
      return { word: job.finished_at ? 'Stopped' : 'Stopping', tone: 'neutral' }
    case 'failed':
      return { word: 'Failed', tone: 'crimson' }
    case 'done_with_errors':
      return { word: 'Finished with errors', tone: 'ochre', Icon: TriangleAlert }
    default:
      return { word: 'Finished', tone: 'moss' }
  }
}
