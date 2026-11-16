import type { JSX } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { Pill } from '../common/Pill'
import { exactTime, relativeTime } from '../common/relativeTime'
import { stageOf } from '../run/stages'
import { HistoryDiff } from './HistoryDiff'
import { type EntryView, statOf } from './historyModel'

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
  const dotToneClass =
    view.tone === 'human'
      ? 'border-moss'
      : view.tone === 'clear'
        ? 'border-crimson'
        : 'border-indigo-solid'

  const dotFillClass = view.isCurrent
    ? 'bg-indigo-solid outline-3 outline-indigo-tint'
    : 'bg-surface'

  const showAuthor = view.entry.stage !== 'human' && Boolean(view.entry.author)

  return (
    <li className="relative pb-3.5 pl-[26px] last:pb-0 before:absolute before:left-[7px] before:top-4 before:-bottom-[3px] before:w-0.5 before:bg-rule last:before:hidden">
      <span
        data-testid="history-dot"
        aria-hidden="true"
        className={`absolute left-0.5 top-[5px] size-3 rounded-full border-2 ${dotToneClass} ${dotFillClass}`}
      />

      <button
        type="button"
        aria-expanded={open}
        onClick={onToggle}
        className="flex min-h-[22px] w-full flex-wrap items-center gap-2 rounded-control text-left text-body focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-solid"
      >
        <span className="font-medium">{view.title}</span>
        {view.isCurrent && <Pill tone="indigo">Current</Pill>}
        {(stat.added > 0 || stat.removed > 0) && (
          <span className="inline-flex gap-1.5 text-meta font-medium">
            {stat.added > 0 && <span className="text-moss">+{stat.added}</span>}
            {stat.removed > 0 && <span className="text-crimson">−{stat.removed}</span>}
          </span>
        )}
        <span className="ml-auto font-mono text-[11px] leading-none text-muted">
          #{view.entry.id}
        </span>
        {open ? (
          <ChevronDown
            size={14}
            strokeWidth={1.75}
            className="shrink-0 text-muted"
            aria-hidden="true"
          />
        ) : (
          <ChevronRight
            size={14}
            strokeWidth={1.75}
            className="shrink-0 text-muted"
            aria-hidden="true"
          />
        )}
      </button>

      <p className="text-meta text-muted">
        <b className="font-semibold text-ink">{stageOf(view.entry.stage).label}</b>
        {showAuthor && <>, {view.entry.author}</>}
        {', '}
        <time dateTime={view.entry.created_at} title={exactTime(view.entry.created_at)}>
          {relativeTime(view.entry.created_at)}
        </time>
      </p>

      {open && (
        <div className="mt-1">
          {view.entry.note && <p className="mt-1 text-body">{view.entry.note}</p>}
          {view.change.kind === 'diff' && <HistoryDiff diff={view.change.diff} />}
          {view.change.kind === 'same' && (
            <p className="mt-2 text-meta text-muted">No change</p>
          )}
          {view.change.kind === 'none' && (
            <p className="mt-1 text-meta text-muted">No change to the text</p>
          )}
        </div>
      )}
    </li>
  )
}
