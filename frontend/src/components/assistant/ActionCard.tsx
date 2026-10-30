import { LoaderCircle } from 'lucide-react'
import type { AssistantMessage } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { Card } from '../common/Card'
import { primaryButton, secondaryButton } from '../common/buttons'
import { MaskedText } from '../common/MaskedText'
import { diffRows } from '../lines/diffRows'
import { HistoryDiff } from '../lines/HistoryDiff'
import { linkify } from './linkify'

const RUN_LABEL: Record<string, string> = { edit_line: 'Save edit', approve_line: 'Approve' }

/** One tool call the assistant wants to make, and how it ended. Pure: the panel answers through `onAnswer`. */
export function ActionCard({ slug, row, disabled, onAnswer }: {
  slug: string
  row: AssistantMessage
  disabled: boolean
  onAnswer: (answer: 'run' | 'cancel') => void | Promise<void>
}) {
  const card = row.card
  if (!card) return null
  return (
    <Card className="flex flex-col gap-2 p-3 text-body text-ink">
      <p className="font-semibold">{row.label ?? card.tool}</p>
      <p className="whitespace-pre-wrap break-words">{linkify(card.summary, slug)}</p>
      {card.reason.trim() && <p className="rounded-control bg-why px-2 py-1 text-meta text-ink">Why: {card.reason}</p>}
      {card.notice?.split('\n').map((line, i) => (
        <div key={i} className="rounded-control bg-ochre-tint px-2 py-1 text-meta text-ochre-ink">{line}</div>
      ))}
      {card.diff && (
        <div>
          <p className="whitespace-pre-wrap break-words text-meta text-muted"><MaskedText text={card.diff.japanese} /></p>
          <HistoryDiff diff={diffRows(card.diff.current, card.diff.proposed)} />
        </div>
      )}
      {card.state === 'pending' && (
        <div className="flex gap-2">
          <BusyButton className={primaryButton} disabled={disabled} onClick={() => onAnswer('run')}>
            {RUN_LABEL[card.tool] ?? 'Allow'}
          </BusyButton>
          <BusyButton className={secondaryButton} disabled={disabled} onClick={() => onAnswer('cancel')}>Cancel</BusyButton>
        </div>
      )}
      {card.state === 'running' && (
        <p className="flex items-center gap-1.5 text-meta text-muted">
          <LoaderCircle className="size-4 animate-spin" aria-hidden />
          Running
        </p>
      )}
      {card.state === 'ran' && <p className="text-meta text-moss-ink">Done: {card.outcome}</p>}
      {card.state === 'failed' && <p className="text-meta text-crimson">Failed: {card.outcome}</p>}
      {card.state === 'cancelled' && <p className="text-meta text-muted">Cancelled</p>}
      {card.state === 'declined' && <p className="text-meta text-muted">Not run: you sent a new message</p>}
    </Card>
  )
}
