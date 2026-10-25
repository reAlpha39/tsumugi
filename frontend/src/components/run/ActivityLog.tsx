import { memo, useEffect, useRef, useState, type UIEvent } from 'react'
import type { EventOut } from '../../types'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import { stageOf } from './stages'

export type LogView = 'decisions' | 'verbose'

const MESSAGE_TEXT: Record<string, string> = { retry: 'text-ochre-ink', failed: 'text-crimson' }

const UNFOLLOW_PX = 40 // scrolling up this far from the bottom turns Follow live off

// One shared formatter: building one per row (toLocaleTimeString) costs ~10x on long logs.
const TIME = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })

function Note({ event }: { event: EventOut }) {
  const note = typeof event.data.note === 'string' ? event.data.note : null
  const diff = event.data.diff as { before?: unknown; after?: unknown } | undefined
  if (!note && !diff) return null
  return (
    <div className={`mt-1 ml-36 border-l-2 pl-3 ${stageOf(event.stage).bar}`}>
      {note && <p>{note}</p>}
      {diff && (
        <>
          <p className="text-crimson line-through">{String(diff.before ?? '')}</p>
          <p className="text-moss">{String(diff.after ?? '')}</p>
        </>
      )}
    </div>
  )
}

function Detail({ event }: { event: EventOut }) {
  const detail = typeof event.data.detail === 'string' ? event.data.detail : null
  if (!detail) return null
  return (
    <div className={`mt-1 ml-36 border-l-2 pl-3 ${stageOf(event.stage).bar}`}>
      <p className="whitespace-pre-wrap break-words text-muted">{detail}</p>
    </div>
  )
}

// Memoized: events keep their identity across appends, so a stream update renders only the new rows.
const Row = memo(function Row({ event, view }: { event: EventOut; view: LogView }) {
  const stage = stageOf(event.stage)
  return (
    <li className="py-1">
      <div className="flex gap-3">
        <span className="w-16 shrink-0 text-muted">{TIME.format(new Date(event.created_at))}</span>
        <span className={`w-14 shrink-0 font-medium ${stage.text}`}>{stage.label}</span>
        <span className={`min-w-0 ${MESSAGE_TEXT[event.kind] ?? ''}`}>{event.message}</span>
      </div>
      {event.decision && <Note event={event} />}
      {view === 'verbose' && event.kind === 'failed' && <Detail event={event} />}
    </li>
  )
})

interface ActivityLogProps {
  events: EventOut[]
  view: LogView
  onViewChange: (view: LogView) => void
  running?: boolean // adds the "Waiting for reply" row
  className?: string
}

/** "Live log": the run's events, Decisions or Verbose, filtered by stage. */
export function ActivityLog({ events, view, onViewChange, running = false, className }: ActivityLogProps) {
  const [stage, setStage] = useState('all')
  const [follow, setFollow] = useState(true)
  const end = useRef<HTMLDivElement>(null)

  const stages = [...new Set(events.map((event) => event.stage))]
  const shown = events.filter(
    (event) => (view === 'verbose' || event.decision) && (stage === 'all' || event.stage === stage),
  )

  useEffect(() => {
    if (follow) end.current?.scrollIntoView?.({ block: 'end' }) // jsdom has no scrollIntoView
  }, [events, follow])

  const onScroll = (e: UIEvent<HTMLDivElement>) => {
    const el = e.currentTarget
    if (el.scrollHeight - el.scrollTop - el.clientHeight > UNFOLLOW_PX) setFollow(false)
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
      >
        {shown.length === 0 && (
          <p className="text-muted">
            {view === 'decisions' ? 'No decisions yet. Switch to Verbose to see every step.' : 'No activity yet.'}
          </p>
        )}
        <ol>
          {shown.map((event) => (
            <Row key={event.id} event={event} view={view} />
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
        <div ref={end} />
      </ScrollRegion>
    </Card>
  )
}
