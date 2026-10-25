import { memo, useEffect, useRef, useState, type UIEvent } from 'react'
import type { EventOut } from '../../types'
import { stageOf } from './stages'

export type LogView = 'decisions' | 'verbose'

const MESSAGE_TEXT: Record<string, string> = { retry: 'text-ochre-ink', failed: 'text-crimson' }

const UNFOLLOW_PX = 40 // scrolling up this far from the bottom turns Follow live off

// One shared formatter: building one per row (toLocaleTimeString) costs ~10x on long logs.
const TIME = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })

const toggleClass = (on: boolean) =>
  `h-7 px-3 text-body ${on ? 'bg-indigo-tint font-medium text-indigo' : 'bg-surface text-ink hover:bg-paper'}`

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
}

/** "What the agents are doing": the run's events, Decisions or Verbose, filtered by stage. */
export function ActivityLog({ events, view, onViewChange, running = false }: ActivityLogProps) {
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
    <section aria-labelledby="activity" className="flex min-w-0 flex-1 flex-col">
      <div className="flex items-center gap-4 border-b border-rule px-6 py-2">
        <h2 id="activity" className="text-pane font-semibold">
          What the agents are doing
        </h2>
        <div className="flex overflow-hidden rounded-control border border-rule">
          <button
            type="button"
            aria-pressed={view === 'decisions'}
            className={toggleClass(view === 'decisions')}
            onClick={() => onViewChange('decisions')}
          >
            Decisions
          </button>
          <button
            type="button"
            aria-pressed={view === 'verbose'}
            className={`border-l border-rule ${toggleClass(view === 'verbose')}`}
            onClick={() => onViewChange('verbose')}
          >
            Verbose
          </button>
        </div>
        <label className="ml-auto flex items-center gap-2">
          <input
            type="checkbox"
            role="switch"
            className="accent-indigo"
            checked={follow}
            onChange={(e) => setFollow(e.target.checked)}
          />
          Follow live
        </label>
      </div>
      <div className="flex gap-2 border-b border-rule px-6 py-2">
        {['all', ...stages].map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={stage === key}
            className={`rounded-control border ${stage === key ? 'border-indigo' : 'border-rule'} ${toggleClass(stage === key)}`}
            onClick={() => setStage(key)}
          >
            {key === 'all' ? 'All' : stageOf(key).label}
          </button>
        ))}
      </div>
      {/* ponytail: renders every event; virtualize (@tanstack/react-virtual) if long runs get slow */}
      <div className="min-h-0 flex-1 overflow-auto px-6 py-2" onScroll={onScroll}>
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
      </div>
    </section>
  )
}
