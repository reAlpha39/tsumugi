import { Card } from '../common/Card'
import type { OverviewProgress } from '../../types'

type Segment = 'accepted' | 'approved' | 'edited' | 'triage' | 'drafted' | 'untranslated'

const SEGMENTS: { key: Segment; label: string; color: string }[] = [
  { key: 'accepted', label: 'Accepted', color: 'bg-moss' },
  { key: 'approved', label: 'Approved', color: 'bg-indigo-solid' },
  { key: 'edited', label: 'Edited', color: 'bg-indigo-line' },
  { key: 'triage', label: 'In Triage', color: 'bg-ochre' },
  { key: 'drafted', label: 'Drafted', color: 'bg-step' },
  { key: 'untranslated', label: 'Untranslated', color: 'bg-rule' },
]

/** A segment's share of the bar; an empty project gives 0, never NaN. */
const widthOf = (count: number, total: number): string => `${total === 0 ? 0 : Math.round((count / total) * 10000) / 100}%`

/** How far the project is: one bar split by line status, and a legend that carries the counts as text. */
export function ProgressCard({ progress }: { progress: OverviewProgress }) {
  return (
    <Card as="section" aria-labelledby="overview-progress" className="px-5 py-4">
      <h3 id="overview-progress" className="text-pane font-semibold">
        Progress
      </h3>
      <p className="mt-1 text-body">{`${progress.done} of ${progress.total} lines`}</p>
      <div aria-hidden="true" className="mt-3 flex h-2 overflow-hidden rounded-full bg-rule">
        {SEGMENTS.map(({ key, color }) => (
          <span key={key} data-segment={key} className={`h-full ${color}`} style={{ width: widthOf(progress[key], progress.total) }} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-meta text-muted">
        {SEGMENTS.map(({ key, label, color }) => (
          <li key={key} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${color}`} />
            <span>{label}</span>
            <span className="font-medium text-ink">{progress[key]}</span>
          </li>
        ))}
      </ul>
    </Card>
  )
}
