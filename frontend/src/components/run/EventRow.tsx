import { memo, type JSX } from 'react'
import type { EventOut } from '../../types'
import { formatTime } from './figures'
import { stageOf } from './stages'

export type LogView = 'decisions' | 'verbose'

const MESSAGE_TEXT: Record<string, string> = { retry: 'text-ochre-ink', failed: 'text-crimson' }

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
export const EventRow = memo(function EventRow({ event, view }: { event: EventOut; view: LogView }): JSX.Element {
  const stage = stageOf(event.stage)
  return (
    <li className="py-1">
      <div className="flex gap-3">
        <span className="w-16 shrink-0 text-muted">{formatTime(event.created_at)}</span>
        <span className={`w-14 shrink-0 font-medium ${stage.text}`}>{stage.label}</span>
        <span className={`min-w-0 ${MESSAGE_TEXT[event.kind] ?? ''}`}>{event.message}</span>
      </div>
      {event.decision && <Note event={event} />}
      {view === 'verbose' && event.kind === 'failed' && <Detail event={event} />}
    </li>
  )
})
