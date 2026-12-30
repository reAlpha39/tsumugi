import { useEffect, useLayoutEffect, useRef, useState, type UIEvent } from 'react'
import type { EventOut } from '../../types'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import { EventList } from './EventList'
import type { LogView } from './EventRow'
import { stageOf } from './stages'

export type { LogView }

const UNFOLLOW_PX = 40 // scrolling up this far from the bottom turns Auto-scroll off; scrolling back within it turns it on

interface ActivityLogProps {
  events: EventOut[]
  view: LogView
  onViewChange: (view: LogView) => void
  running?: boolean // adds the "Waiting for reply" row
  loading?: boolean // the history is still downloading: no "nothing yet" message
  slug?: string // lets the line ids in a message link to Scripts
  shown?: boolean // false while the phone's switch hides the log; showing it again follows the newest row
  className?: string
}

/** "Live log": the run's events, Decisions or Verbose, filtered by stage. */
export function ActivityLog({ events, view, onViewChange, running = false, loading = false, slug, shown = true, className }: ActivityLogProps) {
  const [stage, setStage] = useState('all')
  const [follow, setFollow] = useState(true)
  const region = useRef<HTMLDivElement>(null)
  const lastTop = useRef(0)
  const savedTop = useRef(0) // display:none drops a region's scroll offset, so a hidden log's is kept here

  const stages = [...new Set(events.map((event) => event.stage))]
  const rows = events.filter(
    (event) => (view === 'verbose' || (view === 'errors' ? event.kind === 'failed' : event.decision)) && (stage === 'all' || event.stage === stage),
  )

  // Before the paint: past EVENT_STEP rows the list drops rows at the top, the browser then scrolls the shorter log up,
  // and onScroll would take that for the owner scrolling up and turn Auto-scroll off.
  useLayoutEffect(() => {
    // Only the log scrolls: scrollIntoView would also scroll the page around a log that sits in a scrolling page.
    const el = region.current
    if (follow && el) el.scrollTop = el.scrollHeight
  }, [events, follow, view, stage, running])

  useEffect(() => {
    // A notice above the log or a smaller window hides the newest row. Only the log's own box is watched, not its
    // content: opening a row's details must not scroll them away.
    const el = region.current
    if (!follow || !el || !window.ResizeObserver) return // jsdom has none
    const observer = new ResizeObserver(() => {
      el.scrollTop = el.scrollHeight
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [follow])

  useEffect(() => {
    // A hidden log has no height to scroll: showing it follows the newest row, or puts a reader who scrolled up back.
    const el = region.current
    if (!el) return
    if (!shown) savedTop.current = lastTop.current
    else if (follow) el.scrollTop = el.scrollHeight
    else el.scrollTop = savedTop.current
  }, [shown]) // eslint-disable-line react-hooks/exhaustive-deps -- runs only when the log is shown or hidden

  const onScroll = (e: UIEvent<HTMLDivElement>) => {
    // Only scrolling up unfollows: a burst of new rows also fires a scroll event far from the new bottom.
    const el = e.currentTarget
    if (!shown) return // a hidden log reports a zero offset
    const up = el.scrollTop < lastTop.current
    lastTop.current = el.scrollTop
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight <= UNFOLLOW_PX
    if (atBottom) setFollow(true)
    else if (up) setFollow(false)
  }

  return (
    <Card
      as="section"
      aria-labelledby="live-log"
      className={['flex min-h-0 min-w-0 flex-1 flex-col', className].filter(Boolean).join(' ')}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-rule px-4 py-3">
        <h2 id="live-log" className="font-semibold text-pane max-[720px]:sr-only">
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
            aria-pressed={view === 'errors'}
            className={`rounded px-2.5 py-0.5 transition-colors ${view === 'errors' ? 'bg-surface font-medium text-ink' : 'text-muted hover:text-ink'}`}
            onClick={() => onViewChange('errors')}
          >
            Errors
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
        <div className="flex flex-wrap items-center gap-1 max-[720px]:order-last max-[720px]:w-full max-[720px]:flex-nowrap max-[720px]:overflow-x-auto">
          {['all', ...stages].map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={stage === key}
              className={`shrink-0 rounded-full px-2.5 py-0.5 text-meta transition-colors ${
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
        <label className="ml-auto flex items-center gap-2 text-meta text-muted">
          <input
            type="checkbox"
            role="switch"
            className="accent-indigo-solid"
            checked={follow}
            onChange={(e) => setFollow(e.target.checked)}
          />
          Auto-scroll
        </label>
      </div>
      <ScrollRegion
        label="Live log entries"
        className="@container flex-1 px-4 py-2"
        onScroll={onScroll}
        innerRef={region}
        // Past EVENT_STEP rows the list drops rows at the top; a scroll anchor would then move the view up and unfollow.
        style={follow ? { overflowAnchor: 'none' } : undefined}
      >
        {rows.length === 0 && !loading && (
          <p className="text-muted">
            {view === 'decisions' ? 'No decisions yet. Switch to Verbose to see every step.' : view === 'errors' ? 'No errors yet.' : 'No activity yet.'}
          </p>
        )}
        <EventList events={rows} view={view} slug={slug}>
          {running && (
            <li className="flex items-center gap-3 py-1 text-muted">
              <span className="flex w-16 shrink-0 justify-end pr-1">
                <span className="size-2 rounded-full bg-indigo-solid motion-safe:animate-pulse" aria-hidden="true" />
              </span>
              Waiting for reply
            </li>
          )}
        </EventList>
      </ScrollRegion>
    </Card>
  )
}
