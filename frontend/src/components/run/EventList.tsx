import { useState, type ReactNode } from 'react'
import type { EventOut } from '../../types'
import { EventRow, type LogView } from './EventRow'

// Rows rendered at once: every row of a long run (15,000 events, 25,000 DOM nodes in Decisions) took seconds to show.
export const EVENT_STEP = 500

interface EventListProps {
  events: EventOut[]
  view: LogView
  slug?: string
  children?: ReactNode // rows after the events, inside the list
}

/** The newest events of a log, with a button that shows earlier ones a step at a time. */
export function EventList({ events, view, slug, children }: EventListProps) {
  const [limit, setLimit] = useState(EVENT_STEP)
  const hidden = Math.max(0, events.length - limit)
  return (
    <>
      {hidden > 0 && (
        <button
          type="button"
          className="mb-2 text-meta text-muted hover:text-ink"
          onClick={() => setLimit((n) => n + EVENT_STEP)}
        >
          Show {Math.min(hidden, EVENT_STEP)} earlier ({hidden} not shown)
        </button>
      )}
      <ol>
        {events.slice(hidden).map((event) => (
          <EventRow key={event.id} event={event} view={view} slug={slug} />
        ))}
        {children}
      </ol>
    </>
  )
}
