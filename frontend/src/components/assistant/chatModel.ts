import type { AssistantMessage, ChatState } from '../../types'

/** The highest message id held, 0 for none. */
export const cursorOf = (messages: AssistantMessage[]): number => messages.reduce((max, m) => Math.max(max, m.id), 0)

/**
 * Folds a chat answer into the held rows: by id, so a card that changed in place replaces its old row. An empty
 * chat, or one whose last id is below the cursor, was cleared elsewhere (ids restart at 1): the answer replaces all.
 */
export function mergeChat(held: AssistantMessage[], incoming: ChatState): AssistantMessage[] {
  if (incoming.last_id === null || incoming.last_id < cursorOf(held)) return incoming.messages
  return upsertMessages(held, incoming.messages)
}

/** The held rows with `incoming` folded in by id, in id order. It never drops a row: the caller has already decided there was no reset. */
export function upsertMessages(held: AssistantMessage[], incoming: AssistantMessage[]): AssistantMessage[] {
  const byId = new Map(held.map((m) => [m.id, m]))
  for (const m of incoming) byId.set(m.id, m)
  return [...byId.values()].sort((a, b) => a.id - b.id)
}

const isShownAnswer = (m: AssistantMessage) => m.role === 'assistant' && m.kind === 'text' && !!m.text?.trim()

/** Tokens and cost of the model calls behind the answer at `index`: the assistant rows since the last user row or answer. */
export function turnTokens(messages: AssistantMessage[], index: number) {
  let start = index
  while (start > 0 && messages[start - 1].role !== 'user' && !isShownAnswer(messages[start - 1])) start--
  const steps = messages.slice(start, index + 1).filter((m) => m.role === 'assistant')
  const sum = (pick: (m: AssistantMessage) => number | null) => {
    const counted = steps.map(pick).filter((n): n is number => n !== null)
    return counted.length ? counted.reduce((a, b) => a + b, 0) : null
  }
  const tokens_in = sum((m) => m.tokens_in)
  const tokens_out = sum((m) => m.tokens_out)
  const cost = sum((m) => m.cost)
  if (tokens_in === null && tokens_out === null && cost === null) return null
  return { tokens_in: tokens_in ?? 0, tokens_out: tokens_out ?? 0, cost }
}

/** The call ids that card rows hold, so the tool rows paired with them are not drawn twice. */
export const cardTools = (messages: AssistantMessage[]): Set<string> =>
  new Set(messages.flatMap((m) => (m.card ? [m.card.tool_call_id] : [])))
