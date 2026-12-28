import { memo, useMemo, type JSX } from 'react'
import type { EventOut } from '../../types'
import { LineLink } from '../common/LineLink'
import { diffRows } from '../lines/diffRows'
import { HistoryDiff } from '../lines/HistoryDiff'
import { FailureDiagnostics } from '../logs/FailureDiagnostics'
import { formatTime } from './figures'
import { stageOf } from './stages'

export type LogView = 'decisions' | 'verbose' | 'errors'

const MESSAGE_TEXT: Record<string, string> = {
  retry: 'text-ochre-ink',
  warning: 'text-ochre-ink',
  failed: 'text-crimson',
  fallback: 'text-indigo',
}

interface Sides {
  before?: unknown
  after?: unknown
}

const sidesOf = (value: unknown): Sides => (typeof value === 'object' && value !== null ? (value as Sides) : {})

function Note({ event }: { event: EventOut }) {
  const rawNote = typeof event.data.note === 'string' ? event.data.note : null
  const note = event.kind === 'failed' && rawNote && event.message.includes(rawNote) ? null : rawNote
  const { before, after } = sidesOf(event.data.diff)
  // The change of an auto-fix repair as the History pane shows one; odd data (a missing or non-text side) shows no diff.
  // Computed once per repair, so switching Decisions and Verbose does not diff every row again.
  const change = useMemo(
    () => (typeof before === 'string' && typeof after === 'string' ? diffRows(before, after) : null),
    [before, after],
  )
  if (!note && !change) return null
  return (
    <div className={`mt-1 ml-42 @max-[480px]:ml-0 border-l-2 pl-3 ${event.kind === 'failed' ? 'border-crimson/40' : stageOf(event.stage).bar}`}>
      {note && <p>{note}</p>}
      {change && <HistoryDiff diff={change} />}
    </div>
  )
}

const LINE_REF = /(#\d+)/
const BREAKABLE_ID = /^(?:[a-fA-F0-9]{16,}|(?=[a-zA-Z0-9_-]{16,}$)(?=[a-zA-Z0-9_-]*[_0-9])[a-zA-Z0-9_-]+)$/
const breakable = (token: string) => /[\\/]/.test(token) || BREAKABLE_ID.test(token.replace(/^[^a-zA-Z0-9_]+|[^a-zA-Z0-9_]+$/g, ''))

/** Paths and long identifiers containing digits or underscores may wrap; ordinary prose remains whole. */
function BreakableText({ text }: { text: string }) {
  return <>{text.split(/(\s+)/).map((part, i) =>
    breakable(part) ? <span key={i} className="wrap-anywhere">{part}</span> : part,
  )}</>
}

/** The message with each `#<id>` of the event's own line_ids as a link to that line in Scripts. */
function Message({ event, slug }: { event: EventOut; slug?: string }) {
  return <>{event.message.split(LINE_REF).map((part, i) => {
    const id = Number(part.slice(1))
    if (slug && i % 2 === 1 && event.line_ids.includes(id)) return <LineLink key={i} slug={slug} id={id} />
    return <BreakableText key={i} text={part} />
  })}</>
}

// folded: an agent's tool output can run to thousands of characters, so it opens on a click
function Detail({ event, folded = false }: { event: EventOut; folded?: boolean }) {
  const detail = typeof event.data.detail === 'string' ? event.data.detail : null
  if (!detail) return null
  const text = <p className="whitespace-pre-wrap text-muted"><BreakableText text={detail} /></p>
  return (
    <div className={`mt-1 ml-42 @max-[480px]:ml-0 border-l-2 pl-3 ${stageOf(event.stage).bar}`}>
      {folded ? (
        <details>
          <summary className="cursor-pointer text-meta text-muted hover:text-ink">Show more</summary>
          {text}
        </details>
      ) : (
        text
      )}
    </div>
  )
}

// Memoized: events keep their identity across appends, so a stream update renders only the new rows.
export const EventRow = memo(function EventRow({
  event,
  view,
  slug,
}: {
  event: EventOut
  view: LogView
  slug?: string // with it, the line ids in the message link to Scripts; without it the message is plain text
}): JSX.Element {
  const stage = stageOf(event.stage)
  return (
    <li className="py-1">
      <div className="flex gap-3 @max-[480px]:flex-wrap">
        <span className="w-16 shrink-0 text-muted">{formatTime(event.created_at)}</span>
        {/* As wide as "Route review" needs; the ml-42 of the notes is this column, the time and the two gaps. */}
        <span className={`w-20 shrink-0 break-words font-medium ${stage.text}`}>{stage.label}</span>
        <span className={`min-w-0 @max-[480px]:basis-full ${MESSAGE_TEXT[event.kind] ?? ''}`}>
          <Message event={event} slug={slug} />
        </span>
      </div>
      {event.decision && <Note event={event} />}
      {(view === 'verbose' || view === 'errors') && event.kind === 'failed' && <Detail event={event} />}
      {(view === 'verbose' || view === 'errors') && event.kind === 'failed' && (
        <div className="ml-42 @max-[480px]:ml-0">
          <FailureDiagnostics data={event.data.diagnostics} slug={slug} />
        </div>
      )}
      {view === 'verbose' && (event.kind === 'output' || event.kind === 'tool') && <Detail event={event} folded />}
    </li>
  )
})
