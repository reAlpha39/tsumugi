import { Check } from 'lucide-react'
import type { JSX } from 'react'
import type { JobOut } from '../../types'
import { Card } from '../common/Card'
import { batchWait, fallbackCounts, stageCount } from './stages'

const fmt = (n: number) => n.toLocaleString('en-US')

/** The phone's vertical stage list: every stage with its state and count, and the fallback line under it. */
export function StageList({ job, className = '' }: { job: JobOut | null; className?: string }): JSX.Element | null {
  const stages = job?.stages ?? []
  if (!job || stages.length === 0) return null

  const isLive = job.status === 'running' || job.status === 'queued'
  const wait = batchWait(job)
  const fb = fallbackCounts(job)

  return (
    <Card as="section" aria-labelledby="run-stages" className={`shrink-0 p-4 ${className}`}>
      <h2 id="run-stages" className="border-b border-rule pb-2 font-semibold text-pane">
        Stages
      </h2>
      <ol className="mt-2">
        {stages.map((s) => {
          const isCurrent = isLive && s.state === 'current'
          const count = stageCount(s, wait)
          return (
            <li
              key={s.key}
              aria-current={isCurrent ? 'step' : undefined}
              className={`flex items-center gap-2 py-1 ${isCurrent ? 'font-medium text-indigo' : s.state === 'done' ? '' : 'text-muted'}`}
            >
              {s.state === 'done' ? (
                <Check size={16} className="shrink-0 text-moss" aria-label="done" />
              ) : (
                <span
                  aria-hidden="true"
                  className={`size-2.5 shrink-0 rounded-full ${isCurrent ? 'bg-indigo-solid' : 'border-2 border-step'}`}
                />
              )}
              <span>{s.label}</span>
              {count && <span className="ml-auto text-muted">{count}</span>}
            </li>
          )
        })}
      </ol>
      {fb && (
        <p className="mt-1 text-indigo text-meta">{`${fmt(fb.answered)} answered by fallback (${fmt(fb.blocked)} blocked, ${fmt(fb.failed)} failed)`}</p>
      )}
    </Card>
  )
}
