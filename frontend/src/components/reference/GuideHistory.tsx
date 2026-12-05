import { useState, type JSX } from 'react'
import type { StyleGuideHistoryItem } from '../../types'
import { TimelineItem } from '../common/TimelineItem'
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

const Lines = ({ lines, tone }: { lines: string[]; tone: string }) =>
  lines.map((line, i) => (
    <p key={`${i}-${line}`} className={`rounded px-1.5 py-0.5 text-body whitespace-pre-wrap ${tone}`}>{line}</p>
  ))

interface EntryProps extends Pick<Props, 'busy' | 'locked' | 'onRestoreVersion' | 'onRestoreRejected'> {
  item: StyleGuideHistoryItem
  open: boolean
  onToggle: () => void
}

function Entry({ item, open, onToggle, busy, locked, onRestoreVersion, onRestoreRejected }: EntryProps): JSX.Element {
  const added = item.type === 'version' ? item.added : []
  const removed = item.type === 'version' ? item.removed : []
  const when = item.who ? `${shortDate(item.at)} · ${item.who}` : shortDate(item.at)
  const restore = () => (item.type === 'version' ? onRestoreVersion(item.id) : onRestoreRejected(item.proposal_id))
  return (
    <TimelineItem
      tone={item.who === 'you' ? 'moss' : 'indigo'}
      current={isCurrent(item)}
      title={historyLabel(item)}
      added={added.length}
      removed={removed.length}
      open={open}
      onToggle={canOpen(item) ? onToggle : undefined}
      meta={
        <>
          <span>{when}</span>
          {!isCurrent(item) && (
            <button
              type="button"
              disabled={busy || locked}
              onClick={restore}
              className="ml-auto rounded-control px-1.5 py-0.5 text-meta text-indigo hover:underline disabled:opacity-50"
            >
              Restore
            </button>
          )}
        </>
      }
    >
      {canOpen(item) && (
        <div className="mt-1 space-y-1">
          <Lines lines={removed} tone="bg-crimson-tint text-crimson" />
          <Lines lines={added} tone="bg-moss-tint text-moss-ink" />
        </div>
      )}
    </TimelineItem>
  )
}

/** The guide's timeline, newest first. One entry opens at a time; Restore is off while busy or while the guide is in Edit. */
export function GuideHistory({ items, busy, locked, onRestoreVersion, onRestoreRejected }: Props): JSX.Element | null {
  const [openKey, setOpenKey] = useState<string | null>(null)
  if (items.length === 0) return null
  return (
    <aside aria-label="History" className="mt-8 border-t border-rule pt-6 xl:sticky xl:top-0 xl:mt-0 xl:self-start xl:border-t-0 xl:pt-0">
      <h3 className="mb-3 text-meta font-semibold text-muted">History</h3>
      <ol className="flex flex-col">
        {items.map((item) => {
          const key = keyOf(item)
          return (
            <Entry
              key={key}
              item={item}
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
