import { useEffect, useRef, type ReactNode } from 'react'
import type { AssistantMessage } from '../../types'
import { ScrollRegion } from '../common/ScrollRegion'
import { cardTools, turnTokens } from './chatModel'
import { MessageRow } from './MessageRow'

interface Props {
  slug: string
  messages: AssistantMessage[]
  renderCard: (row: AssistantMessage) => ReactNode
}

/** The chat rows in order, scrolled to the end when one is added. A tool row whose call has a card is left out: the card carries the outcome. */
export function MessageList({ slug, messages, renderCard }: Props) {
  const region = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (region.current) region.current.scrollTop = region.current.scrollHeight
  }, [messages.length])
  const paired = cardTools(messages)
  const newestLimit = messages.findLast((m) => m.role === 'assistant' && m.kind === 'limit')?.id
  return (
    <ScrollRegion label="Assistant chat" className="flex flex-col gap-3 p-4" innerRef={region} aria-live="polite">
      {messages.map((row, i) => {
        if (row.role === 'card') return <div key={row.id}>{renderCard(row)}</div>
        if (row.role === 'tool' && row.tool_call_id && paired.has(row.tool_call_id)) return null
        return <MessageRow key={row.id} slug={slug} row={row} tokens={row.role === 'assistant' && row.kind === 'text' ? turnTokens(messages, i) : null} canContinue={row.id === newestLimit} />
      })}
    </ScrollRegion>
  )
}
