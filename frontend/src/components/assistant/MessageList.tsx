import { LoaderCircle } from 'lucide-react'
import { useEffect, useRef, type ReactNode } from 'react'
import type { AssistantMessage } from '../../types'
import { ScrollRegion } from '../common/ScrollRegion'
import { cardTools, turnTokens } from './chatModel'
import { linkifyBold } from './linkify'
import { MessageRow } from './MessageRow'

interface Props {
  slug: string
  messages: AssistantMessage[]
  renderCard: (row: AssistantMessage) => ReactNode
  /** The answer streamed so far, before its row is saved. */
  partial?: string | null
  /** A turn is running and no card shows its own progress: the list ends with Working, or Writing while text streams. */
  working?: boolean
}

/** The chat rows in order, scrolled to the end when one is added or the streamed answer grows. A tool row whose call has a card is left out: the card carries the outcome. */
export function MessageList({ slug, messages, renderCard, partial = null, working = false }: Props) {
  const region = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (region.current) region.current.scrollTop = region.current.scrollHeight
  }, [messages.length, partial, working])
  const paired = cardTools(messages)
  const newestLimit = messages.findLast((m) => m.role === 'assistant' && m.kind === 'limit')?.id
  return (
    <ScrollRegion label="Assistant chat" className="flex flex-1 flex-col gap-3 p-4" innerRef={region} aria-live="polite">
      {messages.map((row, i) => {
        if (row.role === 'card') return <div key={row.id}>{renderCard(row)}</div>
        if (row.role === 'tool' && row.tool_call_id && paired.has(row.tool_call_id)) return null
        return <MessageRow key={row.id} slug={slug} row={row} tokens={row.role === 'assistant' && row.kind === 'text' ? turnTokens(messages, i) : null} canContinue={row.id === newestLimit} />
      })}
      {/* inert while it grows (out of the live region and of focus); the saved row is read out once */}
      {partial && <p inert className="whitespace-pre-wrap break-words text-body text-ink">{linkifyBold(partial, slug)}</p>}
      {working && (
        <p className="flex items-center gap-1.5 text-meta text-muted">
          <LoaderCircle className="size-4 animate-spin" aria-hidden />
          {partial ? 'Writing' : 'Working'}
        </p>
      )}
    </ScrollRegion>
  )
}
