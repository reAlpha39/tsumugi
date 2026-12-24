import { Card } from '../common/Card'
import { SegmentBar } from '../common/SegmentBar'
import type { OverviewProgress } from '../../types'

type SegmentKey = 'accepted' | 'approved' | 'edited' | 'triage' | 'drafted' | 'untranslated'

const SEGMENTS: { key: SegmentKey; label: string; color: string }[] = [
  { key: 'accepted', label: 'Accepted', color: 'bg-moss' },
  { key: 'approved', label: 'Approved', color: 'bg-indigo-solid' },
  { key: 'edited', label: 'Edited', color: 'bg-indigo-line' },
  { key: 'triage', label: 'In Triage', color: 'bg-ochre' },
  { key: 'drafted', label: 'Drafted', color: 'bg-step' },
  { key: 'untranslated', label: 'Untranslated', color: 'bg-rule' },
]

/** How far the project is: one bar split by line status, and a legend that carries the counts as text. */
export function ProgressCard({ progress }: { progress: OverviewProgress }) {
  return (
    <Card as="section" aria-labelledby="overview-progress" className="px-5 py-4">
      <h3 id="overview-progress" className="text-pane font-semibold">
        Progress
      </h3>
      <p className="mt-1 text-body">{`${progress.done} of ${progress.total} lines`}</p>
      <SegmentBar segments={SEGMENTS.map((segment) => ({ ...segment, count: progress[segment.key] }))} total={progress.total} />
    </Card>
  )
}
