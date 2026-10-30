import { CircleAlert } from 'lucide-react'
import type { AssistantMessage } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { secondaryButton } from '../common/buttons'
import { useAssistant } from './assistantContext'
import { linkify, linkifyBold } from './linkify'

export interface TurnTokens { tokens_in: number; tokens_out: number; cost: number | null }

const COST_SHOWN_DECIMALS = 4

const metaText = ({ tokens_in, tokens_out, cost }: TurnTokens): string =>
  `${tokens_in.toLocaleString('en-US')} in · ${tokens_out.toLocaleString('en-US')} out` +
  (cost === null ? '' : ` · $${cost.toFixed(COST_SHOWN_DECIMALS)}`)

/**
 * One chat row that is not a card; a card is drawn by the caller. `tokens` is the answer's meta, from `turnTokens`.
 * `canContinue` is false for a limit row that a later one replaced: it shows no Continue.
 */
export function MessageRow({ slug, row, tokens, canContinue = true }: {
  slug: string; row: AssistantMessage; tokens: TurnTokens | null; canContinue?: boolean
}) {
  const { send, busy, chat } = useAssistant()
  const text = row.text ?? ''
  if (row.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-card bg-indigo-tint px-3 py-2 text-body text-ink">
          {linkify(text, slug)}
        </div>
      </div>
    )
  }
  if (row.role === 'tool') {
    return (
      <p className="text-meta text-muted">
        {row.label ?? row.tool} ·{' '}
        <span className={row.ok === false ? 'text-crimson' : undefined}>{row.summary}</span>
        {row.kind === 'late' && <span className="text-muted"> finished after Stop</span>}
      </p>
    )
  }
  if (row.role !== 'assistant') return null
  if (row.kind === 'error') {
    return (
      <div className="flex items-start gap-2 text-body text-crimson">
        <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
        <p className="whitespace-pre-wrap break-words">{text}</p>
      </div>
    )
  }
  if (row.kind === 'limit') {
    return (
      <div className="flex flex-col items-start gap-2 rounded-card bg-ochre-tint px-3 py-2 text-body text-ochre-ink">
        <p className="whitespace-pre-wrap break-words">{text}</p>
        {canContinue && (
          <BusyButton className={secondaryButton} disabled={busy || !!chat?.turn.running} onClick={() => send('continue')}>
            Continue
          </BusyButton>
        )}
      </div>
    )
  }
  if (row.kind === 'note') return <p className="text-meta text-muted">{text}</p>
  if (!text.trim()) return null // a step that only called tools
  return (
    <div>
      <p className="whitespace-pre-wrap break-words text-body text-ink">{linkifyBold(text, slug)}</p>
      {tokens && <p className="mt-1 text-meta text-muted">{metaText(tokens)}</p>}
    </div>
  )
}
