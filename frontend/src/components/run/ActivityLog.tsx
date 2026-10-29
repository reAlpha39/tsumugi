import { useEffect, useRef, useState, type UIEvent } from 'react'
import type { EventOut } from '../../types'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import { EventRow, type LogView } from './EventRow'
import { stageOf } from './stages'

export type { LogView }

const UNFOLLOW_PX = 40 // scrolling up this far from the bottom turns Follow live off

interface ActivityLogProps {
  events: EventOut[]
  view: LogView
  onViewChange: (view: LogView) => void
  running?: boolean // adds the "Waiting for reply" row
  slug?: string // lets the line ids in a message link to All lines
  className?: string
}

/** "Live log": the run's events, Decisions or Verbose, filtered by stage. */
export function ActivityLog({ events, view, onViewChange, running = false, slug, className }: ActivityLogProps) {
  const [stage, setStage] = useState('all')
  const [follow, setFollow] = useState(true)
  const region = useRef<HTMLDivElement>(null)
  const lastTop = useRef(0)

  const stages = [...new Set(events.map((event) => event.stage))]
  const shown = events.filter(
    (event) => (view === 'verbose' || event.decision) && (stage === 'all' || event.stage === stage),
  )

  useEffect(() => {
    // Only the log scrolls: scrollIntoView would also scroll the page around a log that sits in a scrolling page.
    const el = region.current
    if (follow && el) el.scrollTop = el.scrollHeight
  }, [events, follow])

  const onScroll = (e: UIEvent<HTMLDivElement>) => {
    // Only scrolling up unfollows: a burst of new rows also fires a scroll event far from the new bottom.
    const el = e.currentTarget
    const up = el.scrollTop < lastTop.current
    lastTop.current = el.scrollTop
    if (up && el.scrollHeight - el.scrollTop - el.clientHeight > UNFOLLOW_PX) setFollow(false)
  }

  return (
    <Card
      as="section"
      aria-labelledby="live-log"
      className={['flex min-h-0 min-w-0 flex-1 flex-col', className].filter(Boolean).join(' ')}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-rule px-4 py-3">
        <h2 id="live-log" className="font-semibold text-pane">
          Live log
        </h2>
        <div className="inline-flex rounded-control border border-rule bg-paper p-0.5 text-meta">
          <button
            type="button"
            aria-pressed={view === 'decisions'}
            className={`rounded px-2.5 py-0.5 transition-colors ${
              view === 'decisions'
                ? 'bg-surface font-medium text-ink'
                : 'text-muted hover:text-ink'
            }`}
            onClick={() => onViewChange('decisions')}
          >
            Decisions
          </button>
          <button
            type="button"
            aria-pressed={view === 'verbose'}
            className={`rounded px-2.5 py-0.5 transition-colors ${
              view === 'verbose'
                ? 'bg-surface font-medium text-ink'
                : 'text-muted hover:text-ink'
            }`}
            onClick={() => onViewChange('verbose')}
          >
            Verbose
          </button>
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-3">
          <div className="flex flex-wrap items-center gap-1">
            {['all', ...stages].map((key) => (
              <button
                key={key}
                type="button"
                aria-pressed={stage === key}
                className={`rounded-full px-2.5 py-0.5 text-meta transition-colors ${
                  stage === key
                    ? 'bg-indigo-tint font-medium text-indigo'
                    : 'text-muted hover:text-ink'
                }`}
                onClick={() => setStage(key)}
              >
                {key === 'all' ? 'All' : stageOf(key).label}
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-meta text-muted">
            <input
              type="checkbox"
              role="switch"
              className="accent-indigo-solid"
              checked={follow}
              onChange={(e) => setFollow(e.target.checked)}
            />
            Follow live
          </label>
        </div>
      </div>
      {/* ponytail: renders every event; virtualize (@tanstack/react-virtual) if long runs get slow */}
      <ScrollRegion
        label="Live log entries"
        className="flex-1 px-4 py-2"
        onScroll={onScroll}
        innerRef={region}
      >
        {shown.length === 0 && (
          <p className="text-muted">
            {view === 'decisions' ? 'No decisions yet. Switch to Verbose to see every step.' : 'No activity yet.'}
          </p>
        )}
        <ol>
          {shown.map((event) => (
            <EventRow key={event.id} event={event} view={view} slug={slug} />
          ))}
          {running && (
            <li className="flex items-center gap-3 py-1 text-muted">
              <span className="flex w-16 shrink-0 justify-end pr-1">
                <span className="size-2 rounded-full bg-indigo-solid motion-safe:animate-pulse" aria-hidden="true" />
              </span>
              Waiting for reply
            </li>
          )}
        </ol>
      </ScrollRegion>
    </Card>
  )
}
