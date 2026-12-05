import type { JSX } from 'react'
import { TimelineItem } from '../common/TimelineItem'
import { exactTime, relativeTime } from '../common/relativeTime'
import { stageOf } from '../run/stages'
import { HistoryDiff } from './HistoryDiff'
import { type EntryView, statOf } from './historyModel'

const TONE = { human: 'moss', clear: 'crimson', agent: 'indigo' } as const

export function HistoryEntryItem({
  view,
  open,
  onToggle,
}: {
  view: EntryView
  open: boolean
  onToggle: () => void
}): JSX.Element {
  const stat = statOf(view)
  const showAuthor = view.entry.stage !== 'human' && Boolean(view.entry.author)
  return (
    <TimelineItem
      tone={TONE[view.tone]}
      current={view.isCurrent}
      title={view.title}
      added={stat.added}
      removed={stat.removed}
      tag={`#${view.entry.id}`}
      open={open}
      onToggle={onToggle}
      meta={
        <p>
          <b className="font-semibold text-ink">{stageOf(view.entry.stage).label}</b>
          {showAuthor && <>, {view.entry.author}</>}
          {', '}
          <time dateTime={view.entry.created_at} title={exactTime(view.entry.created_at)}>
            {relativeTime(view.entry.created_at)}
          </time>
        </p>
      }
    >
      {view.entry.note && <p className="mt-1 text-body">{view.entry.note}</p>}
      {view.change.kind === 'diff' && <HistoryDiff diff={view.change.diff} />}
      {view.change.kind === 'same' && <p className="mt-2 text-meta text-muted">No change</p>}
      {view.change.kind === 'none' && <p className="mt-1 text-meta text-muted">No change to the text</p>}
    </TimelineItem>
  )
}
