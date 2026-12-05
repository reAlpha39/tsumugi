import { useState, type JSX } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import type { StyleGuideHistoryItem } from '../../types'
import { shortDate } from './dates'
import { canOpen, historyLabel } from './styleGuideText'

interface Props {
  items: StyleGuideHistoryItem[]
  busy: boolean
  locked: boolean
  onRestoreVersion: (id: number) => void
  onRestoreRejected: (proposalId: number) => void
}

const keyOf = (item: StyleGuideHistoryItem): string => (item.type === 'version' ? `v${item.id}` : `r${item.proposal_id}`)
const isCurrent = (item: StyleGuideHistoryItem): boolean => item.type === 'version' && item.current

function dotClass(item: StyleGuideHistoryItem): string {
  if (isCurrent(item)) return 'border-indigo-solid bg-indigo-solid outline outline-[3px] outline-indigo-tint'
  return `bg-surface ${item.who === 'you' ? 'border-moss' : 'border-indigo-solid'}`
}

const Lines = ({ lines, tone }: { lines: string[]; tone: string }) =>
  lines.map((line, i) => (
    <p key={`${i}-${line}`} className={`rounded px-1.5 py-0.5 text-body whitespace-pre-wrap ${tone}`}>{line}</p>
  ))

interface EntryProps extends Pick<Props, 'busy' | 'locked' | 'onRestoreVersion' | 'onRestoreRejected'> {
  item: StyleGuideHistoryItem
  isLast: boolean
  open: boolean
  onToggle: () => void
}

function Entry({ item, isLast, open, onToggle, busy, locked, onRestoreVersion, onRestoreRejected }: EntryProps): JSX.Element {
  const label = historyLabel(item)
  const opens = canOpen(item)
  const added = item.type === 'version' ? item.added : []
  const removed = item.type === 'version' ? item.removed : []
  const Chevron = open ? ChevronDown : ChevronRight
  const when = item.who ? `${shortDate(item.at)} · ${item.who}` : shortDate(item.at)
  const restore = () => (item.type === 'version' ? onRestoreVersion(item.id) : onRestoreRejected(item.proposal_id))
  return (
    <li className={`relative pl-[26px] ${isLast ? '' : 'pb-4'}`}>
      {!isLast && <span aria-hidden="true" className="absolute bottom-[-4px] left-[5px] top-4 w-0.5 bg-rule" />}
      <span data-testid="history-dot" aria-hidden="true" className={`absolute left-0 top-1 size-3 rounded-full border-2 ${dotClass(item)}`} />
      <button
        type="button"
        disabled={!opens}
        aria-expanded={opens ? open : undefined}
        onClick={onToggle}
        className="flex w-full min-w-0 items-center gap-2 rounded-control text-left text-body disabled:cursor-default"
      >
        <span title={label} className="min-w-0 flex-1 truncate">{label}</span>
        {added.length > 0 && <span className="text-meta text-moss-ink">+{added.length}</span>}
        {removed.length > 0 && <span className="text-meta text-crimson">{`−${removed.length}`}</span>}
        {opens && <Chevron aria-hidden="true" className="size-3.5 shrink-0 text-muted" />}
      </button>
      <div className="flex items-center justify-between gap-2 text-meta text-muted">
        <span>{when}</span>
        {isCurrent(item) ? (
          <span>Current</span>
        ) : (
          <button
            type="button"
            disabled={busy || locked}
            onClick={restore}
            className="rounded-control px-1.5 py-0.5 text-meta text-indigo hover:underline disabled:opacity-50"
          >
            Restore
          </button>
        )}
      </div>
      {open && (
        <div className="mt-2 space-y-1">
          <Lines lines={removed} tone="bg-crimson-tint text-crimson" />
          <Lines lines={added} tone="bg-moss-tint text-moss-ink" />
        </div>
      )}
    </li>
  )
}

/** The guide's timeline, newest first. One entry opens at a time; Restore is off while busy or while the guide is in Edit. */
export function GuideHistory({ items, busy, locked, onRestoreVersion, onRestoreRejected }: Props): JSX.Element | null {
  const [openKey, setOpenKey] = useState<string | null>(null)
  if (items.length === 0) return null
  return (
    <aside aria-label="History" className="mt-8 border-t border-rule pt-6 xl:sticky xl:top-0 xl:mt-0 xl:self-start xl:border-t-0 xl:pt-0">
      <h3 className="mb-3 text-meta font-semibold text-muted">History</h3>
      <ol>
        {items.map((item, i) => {
          const key = keyOf(item)
          return (
            <Entry
              key={key}
              item={item}
              isLast={i === items.length - 1}
              open={openKey === key}
              onToggle={() => setOpenKey(openKey === key ? null : key)}
              busy={busy}
              locked={locked}
              onRestoreVersion={onRestoreVersion}
              onRestoreRejected={onRestoreRejected}
            />
          )
        })}
      </ol>
    </aside>
  )
}
