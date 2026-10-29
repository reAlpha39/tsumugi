import type { AssistantMessage, ChatState } from '../../types'
import { cardTools, cursorOf, mergeChat, turnTokens, upsertMessages } from './chatModel'

const msg = (id: number, over: Partial<AssistantMessage> = {}): AssistantMessage => ({
  id, role: 'assistant', kind: 'text', text: null, tool_calls: null, card: null, context: null, summary: null, ok: null,
  tool: null, label: null, tokens_in: null, tokens_out: null, cost: null, model: null, created_at: '2026-10-29T00:00:00', ...over,
})
const chat = (messages: AssistantMessage[], last_id: number | null): ChatState => ({
  messages, turn: { running: false }, card: null, mode: 'approval', runner: { name: 'r', ok: true },
  limits: { max_tool_calls: 10 }, last_id,
})
const card = (id: number, state: 'pending' | 'ran') =>
  msg(id, { role: 'card', card: { tool_call_id: `c${id}`, tool: 't', args: {}, summary: '', reason: '', ask: 'mode', notice: null, diff: null, snapshot: {}, state, outcome: null } })

test('mergeChat upserts a changed card by id and keeps order', () => {
  const held = [msg(1, { role: 'user' }), card(2, 'pending')]
  const merged = mergeChat(held, chat([card(2, 'ran'), msg(3)], 3))
  expect(merged.map((m) => m.id)).toEqual([1, 2, 3])
  expect(merged[1].card?.state).toBe('ran')
})

test('mergeChat resets when last_id is below the cursor', () => {
  const held = [msg(1), msg(2), msg(3)]
  expect(mergeChat(held, chat([msg(1, { role: 'user' })], 1)).map((m) => m.id)).toEqual([1])
})

test('mergeChat resets when last_id is null', () => {
  expect(mergeChat([msg(1), msg(2)], chat([], null))).toEqual([])
})

test('cursorOf is the highest id, 0 when empty', () => {
  expect(cursorOf([])).toBe(0)
  expect(cursorOf([msg(4), msg(2)])).toBe(4)
})

test('turnTokens sums the steps of one answer and skips null counts', () => {
  const rows = [
    msg(1, { role: 'user' }),
    msg(2, { tokens_in: 100, tokens_out: 10, cost: 0.5 }),
    msg(3, { role: 'tool' }),
    msg(4, { tokens_in: null, tokens_out: 5, cost: null }),
    msg(5, { text: 'done', tokens_in: 200, tokens_out: 20, cost: 0.25 }),
    msg(6, { role: 'user' }),
    msg(7, { text: 'again', tokens_in: 1, tokens_out: 1 }),
  ]
  expect(turnTokens(rows, 4)).toEqual({ tokens_in: 300, tokens_out: 35, cost: 0.75 })
  expect(turnTokens(rows, 6)).toEqual({ tokens_in: 1, tokens_out: 1, cost: null })
})

test('turnTokens returns null when nothing was counted', () => {
  expect(turnTokens([msg(1, { role: 'user' }), msg(2, { text: 'hi' })], 1)).toBeNull()
})

test('cardTools lists card call ids', () => {
  expect(cardTools([msg(1), card(2, 'ran'), card(3, 'pending')])).toEqual(new Set(['c2', 'c3']))
})

test('upsertMessages folds by id and never drops a held row', () => {
  const held = [msg(1), msg(2), msg(5)]
  expect(upsertMessages(held, [msg(3)]).map((m) => m.id)).toEqual([1, 2, 3, 5])
  expect(upsertMessages(held, []).map((m) => m.id)).toEqual([1, 2, 5])
})
