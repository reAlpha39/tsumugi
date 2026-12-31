import { act, render, screen } from '@testing-library/react'
import { useEffect } from 'react'
import { MemoryRouter, useNavigate } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { AssistantMessage, ChatState } from '../../types'
import { AssistantProvider } from './AssistantProvider'
import { TURN_POLL_MS, useAssistant, useAssistantChanges, useAssistantFocus, type AssistantApi } from './assistantContext'
import { mountToaster, toast } from '../../test/toast'

const msg = (id: number, over: Partial<AssistantMessage> = {}): AssistantMessage => ({
  id, role: 'assistant', kind: 'text', text: null, tool_calls: null, card: null, context: null, summary: null, ok: null,
  tool: null, label: null, tokens_in: null, tokens_out: null, cost: null, model: null, created_at: '2026-10-29T00:00:00', ...over,
})
const chat = (messages: AssistantMessage[], over: Partial<ChatState> = {}): ChatState => ({
  messages, turn: { running: false }, card: null, mode: 'approval', runner: { name: 'r', ok: true },
  limits: { max_tool_calls: 10 }, last_id: messages.length ? Math.max(...messages.map((m) => m.id)) : null, ...over,
})
const card = (id: number, state: 'pending' | 'running' | 'ran') =>
  msg(id, { role: 'card', card: { tool_call_id: `c${id}`, tool: 't', args: {}, summary: '', reason: '', ask: 'mode', notice: null, diff: null, snapshot: {}, state, outcome: null } })

let latest: AssistantApi
let go: (to: string) => void
function Probe() {
  const api = useAssistant()
  const navigate = useNavigate()
  useEffect(() => {
    latest = api
    go = navigate
  })
  return <p data-testid="ids">{api.messages.map((m) => m.id).join(',')}</p>
}
const mount = (slug = 'dc5', path = '/p/dc5/pipeline', child = <Probe />) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <AssistantProvider slug={slug}>{child}</AssistantProvider>
    </MemoryRouter>,
  )
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0) })
const tick = (ms = 1000) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
const ids = () => screen.getByTestId('ids').textContent

let getChat: ReturnType<typeof vi.spyOn<typeof api, 'getChat'>>

beforeEach(() => {
  vi.useFakeTimers()
  localStorage.clear()
  getChat = vi.spyOn(api, 'getChat').mockResolvedValue(chat([msg(1, { role: 'user' }), msg(2)]))
})
afterEach(() => {
  vi.useRealTimers()
})

test('reads the whole chat once, then deltas with after', async () => {
  mount()
  await flush()
  expect(getChat).toHaveBeenCalledTimes(1)
  expect(getChat).toHaveBeenLastCalledWith('dc5', 0)
  expect(ids()).toBe('1,2')
  getChat.mockResolvedValue(chat([msg(3)]))
  await act(async () => latest.reload())
  expect(getChat).toHaveBeenLastCalledWith('dc5', 2)
  expect(ids()).toBe('1,2,3')
})

test('polls fast while a turn runs, to show the answer as it streams, and stops when it ends', async () => {
  getChat.mockResolvedValue(chat([msg(1, { role: 'user' })], { turn: { running: true, partial: 'Hel' } }))
  mount()
  await flush()
  expect(getChat).toHaveBeenCalledTimes(1)
  await tick(TURN_POLL_MS)
  await tick(TURN_POLL_MS)
  expect(getChat).toHaveBeenCalledTimes(3)
  expect(latest.chat?.turn.partial).toBe('Hel')
  getChat.mockResolvedValue(chat([msg(2)], { turn: { running: false } }))
  await tick(TURN_POLL_MS)
  expect(getChat).toHaveBeenCalledTimes(4)
  await tick(5000)
  expect(getChat).toHaveBeenCalledTimes(4)
  expect(latest.chat?.turn.running).toBe(false)
})

test('keeps polling while the panel is closed and clears running', async () => {
  getChat.mockResolvedValue(chat([msg(1, { role: 'user' })], { turn: { running: true } }))
  mount()
  await flush()
  expect(latest.open).toBe(false)
  getChat.mockResolvedValue(chat([msg(2, { text: 'Done.' })]))
  await tick()
  expect(latest.chat?.turn.running).toBe(false)
  expect(ids()).toBe('1,2')
})

test('polls while a held card is running', async () => {
  getChat.mockResolvedValue(chat([card(2, 'running')]))
  mount()
  await flush()
  await tick()
  await tick()
  expect(getChat).toHaveBeenCalledTimes(3)
  getChat.mockResolvedValue(chat([card(2, 'ran')]))
  await tick()
  await tick(3000)
  expect(getChat).toHaveBeenCalledTimes(4)
})

test('reads a delta on navigation and on open', async () => {
  mount()
  await flush()
  getChat.mockResolvedValue(chat([], { last_id: 2 })) // nothing new: a delta still carries the chat's last id
  await act(async () => go('/p/dc5/lines'))
  await flush()
  expect(getChat).toHaveBeenCalledTimes(2)
  expect(getChat).toHaveBeenLastCalledWith('dc5', 2)
  await act(async () => latest.setOpen(true))
  await flush()
  expect(getChat).toHaveBeenCalledTimes(3)
  expect(latest.context.page).toBe('Scripts')
})

test.each([
  ['', 'Reference'],
  ['?tab=style-guide', 'Style guide'],
  ['?tab=audit&item=a3', 'Audit'],
  ['?item=e5', 'Glossary'], // an old link
])('names the page under Reference that is open (%s)', async (search, page) => {
  mount('dc5', `/p/dc5/reference${search}`)
  await flush()
  expect(latest.context.page).toBe(page)
})

test('ignores a response older than the last one applied', async () => {
  mount()
  await flush()
  const slow = Promise.withResolvers<ChatState>()
  getChat.mockReturnValueOnce(slow.promise)
  act(() => latest.reload()) // the slow read, issued first
  getChat.mockResolvedValueOnce(chat([msg(3)]))
  await act(async () => latest.reload()) // the newer read lands first
  expect(ids()).toBe('1,2,3')
  await act(async () => slow.resolve(chat([msg(9)], { turn: { running: true } })))
  expect(ids()).toBe('1,2,3')
  expect(latest.chat?.turn.running).toBe(false)
})

test('send posts the page context and the cursor', async () => {
  const send = vi.spyOn(api, 'sendMessage').mockResolvedValue(chat([msg(3, { role: 'user', text: 'hi' })], { turn: { running: true } }))
  mount('dc5', '/p/dc5/lines', <Focus />)
  await flush()
  await act(async () => { await latest.send('hi') })
  expect(send).toHaveBeenCalledWith('dc5', 'hi', { page: 'Scripts', line_id: 7 }, 2)
  expect(ids()).toBe('1,2,3')
  expect(latest.chat?.turn.running).toBe(true)
})

test('an action answer that lands after a newer read does not wipe history', async () => {
  const post = Promise.withResolvers<ChatState>()
  vi.spyOn(api, 'sendMessage').mockReturnValue(post.promise)
  mount()
  await flush()
  act(() => { void latest.send('hi') }) // after=2
  getChat.mockResolvedValueOnce(chat([msg(3, { role: 'user' }), msg(4), msg(5)])) // a read issued later lands first
  await act(async () => latest.reload())
  expect(ids()).toBe('1,2,3,4,5')
  getChat.mockResolvedValue(chat([], { last_id: 5 })) // the read the dropped answer asks for: nothing new
  await act(async () => post.resolve(chat([msg(3, { role: 'user' })]))) // last_id 3 is below the cursor held now (5)
  expect(ids()).toBe('1,2,3,4,5')
  expect(getChat).toHaveBeenCalledTimes(3) // the dropped answer asks for a delta read, from the cursor held, never from 0
  expect(getChat).toHaveBeenLastCalledWith('dc5', 5)
})

test('a poll issued before an action that lands after it does not undo the answer', async () => {
  const post = Promise.withResolvers<ChatState>()
  const poll = Promise.withResolvers<ChatState>()
  vi.spyOn(api, 'sendMessage').mockReturnValue(post.promise)
  mount()
  await flush()
  getChat.mockReturnValueOnce(poll.promise)
  act(() => latest.reload()) // the poll, issued before the POST answers
  act(() => { void latest.send('hi') })
  await act(async () => post.resolve(chat([msg(3, { role: 'user' })], { turn: { running: true } })))
  expect(latest.chat?.turn.running).toBe(true)
  await act(async () => poll.resolve(chat([], { last_id: 2, turn: { running: false } }))) // served before the POST
  expect(latest.chat?.turn.running).toBe(true)
  expect(ids()).toBe('1,2,3')
})

test('an action answer older than the rows held is dropped for a read, so a card is not put back to running', async () => {
  getChat.mockResolvedValue(chat([msg(1, { role: 'user' }), card(2, 'pending')]))
  const post = Promise.withResolvers<ChatState>()
  vi.spyOn(api, 'answerCard').mockReturnValue(post.promise)
  mount()
  await flush()
  act(() => { void latest.answer(2, 'run') }) // after=2
  getChat.mockResolvedValueOnce(chat([card(2, 'ran'), msg(3, { role: 'tool' })])) // a poll served after the handler finished, arriving first
  await act(async () => latest.reload())
  expect(latest.messages[1].card?.state).toBe('ran')
  getChat.mockResolvedValue(chat([], { last_id: 3 }))
  await act(async () => post.resolve(chat([card(2, 'running')], { turn: { running: true } }))) // served before the poll: last_id 2 < 3
  expect(latest.messages[1].card?.state).toBe('ran')
  expect(latest.chat?.turn.running).toBe(false)
  expect(getChat).toHaveBeenLastCalledWith('dc5', 3)
  const calls = getChat.mock.calls.length
  await tick(5000) // nothing runs any more, so nothing polls
  expect(getChat).toHaveBeenCalledTimes(calls)
})

test('an action that fails reads the chat, so a card another tab answered is not left pending', async () => {
  getChat.mockResolvedValue(chat([msg(1, { role: 'user' }), card(2, 'pending')]))
  vi.spyOn(api, 'answerCard').mockRejectedValue(new api.ApiError(409, { detail: 'That card was already answered.' }))
  mount()
  await flush()
  getChat.mockResolvedValue(chat([card(2, 'running')], { turn: { running: true } }))
  await act(async () => { await latest.answer(2, 'run') })
  expect(toast()).toHaveTextContent('That card was already answered.')
  expect(getChat).toHaveBeenLastCalledWith('dc5', 2)
  expect(latest.messages[1].card?.state).toBe('running')
  expect(latest.chat?.turn.running).toBe(true)
  const calls = getChat.mock.calls.length
  await tick() // and polling has started
  expect(getChat.mock.calls.length).toBeGreaterThan(calls)
})

test('a 409 on send shows the server\'s detail', async () => {
  vi.spyOn(api, 'sendMessage').mockRejectedValue(new api.ApiError(409, { detail: 'A turn is already running.' }))
  mount()
  await flush()
  await act(async () => { await latest.send('hi') })
  expect(toast()).toHaveTextContent('A turn is already running.')
  expect(latest.busy).toBe(false)
})

test('busy is true while an action is out', async () => {
  const pending = Promise.withResolvers<ChatState>()
  vi.spyOn(api, 'stopTurn').mockReturnValue(pending.promise)
  mount()
  await flush()
  act(() => { void latest.stop() })
  expect(latest.busy).toBe(true)
  await act(async () => pending.resolve(chat([msg(1), msg(2)])))
  expect(latest.busy).toBe(false)
})

test('answer posts the answer with the cursor', async () => {
  const answer = vi.spyOn(api, 'answerCard').mockResolvedValue(chat([card(3, 'ran')]))
  mount()
  await flush()
  await act(async () => { await latest.answer(3, 'run') })
  expect(answer).toHaveBeenCalledWith('dc5', 3, 'run', 2)
  expect(ids()).toBe('1,2,3')
})

test('setMode takes the mode from the answer', async () => {
  const put = vi.spyOn(api, 'putAssistantMode').mockResolvedValue({ mode: 'yolo' })
  mount()
  await flush()
  await act(async () => { await latest.setMode('yolo') })
  expect(put).toHaveBeenCalledWith('dc5', 'yolo')
  expect(latest.chat?.mode).toBe('yolo')
})

test('clear empties the chat and reads from 0', async () => {
  const clear = vi.spyOn(api, 'clearChat').mockResolvedValue(undefined)
  mount()
  await flush()
  getChat.mockResolvedValue(chat([]))
  await act(async () => { await latest.clear() })
  expect(clear).toHaveBeenCalledWith('dc5')
  expect(ids()).toBe('')
  expect(getChat).toHaveBeenLastCalledWith('dc5', 0)
})

test('a foreign clear (last_id below the cursor) refetches from 0', async () => {
  mount()
  await flush()
  getChat.mockResolvedValueOnce(chat([msg(1, { role: 'user' })])) // the delta, after=2, from a chat restarted at 1
  getChat.mockResolvedValueOnce(chat([msg(1, { role: 'user' }), msg(2, { text: 'new' })]))
  await act(async () => latest.reload())
  await flush()
  expect(getChat).toHaveBeenNthCalledWith(2, 'dc5', 2)
  expect(getChat).toHaveBeenNthCalledWith(3, 'dc5', 0)
  expect(ids()).toBe('1,2')
  expect(latest.messages[1].text).toBe('new')
})

test('a refetch from 0 after a foreign clear replaces stale rows', async () => {
  mount()
  await flush()
  getChat.mockResolvedValueOnce(chat([msg(1, { role: 'user', text: 'fresh' })])) // delta after=2: restarted chat, last_id 1
  getChat.mockResolvedValueOnce(chat([msg(1, { role: 'user', text: 'fresh' })])) // the refetch from 0: shorter than held
  await act(async () => latest.reload())
  await flush()
  expect(getChat).toHaveBeenLastCalledWith('dc5', 0)
  expect(ids()).toBe('1')
  expect(latest.messages[0].text).toBe('fresh')
})

test('a refetch from 0 of a chat cleared and left empty empties the messages', async () => {
  mount()
  await flush()
  getChat.mockResolvedValue(chat([])) // last_id null for the delta and for the refetch
  await act(async () => latest.reload())
  await flush()
  expect(getChat).toHaveBeenLastCalledWith('dc5', 0)
  expect(ids()).toBe('')
})

test('a send answered with after=0 still only upserts', async () => {
  getChat.mockResolvedValue(chat([]))
  const post = Promise.withResolvers<ChatState>()
  vi.spyOn(api, 'sendMessage').mockReturnValue(post.promise)
  mount()
  await flush()
  act(() => { void latest.send('hi') }) // after=0
  getChat.mockResolvedValue(chat([msg(1, { role: 'user' }), msg(2)]))
  await act(async () => latest.reload())
  await act(async () => post.resolve(chat([msg(1, { role: 'user' })])))
  expect(ids()).toBe('1,2')
})

test('a slug change drops the old project\'s chat', async () => {
  const view = (slug: string) => (
    <MemoryRouter initialEntries={['/p/dc5/pipeline']}>
      <AssistantProvider slug={slug}><Probe /></AssistantProvider>
    </MemoryRouter>
  )
  const { rerender } = render(view('dc5'))
  await flush()
  expect(ids()).toBe('1,2')
  getChat.mockResolvedValue(chat([msg(1, { role: 'user', text: 'other' })]))
  rerender(view('other'))
  expect(ids()).toBe('') // not even for one render
  await flush()
  expect(getChat).toHaveBeenLastCalledWith('other', 0)
  expect(ids()).toBe('1')
})

test('a failed read shows loadError and the next good one clears it', async () => {
  mount()
  await flush()
  getChat.mockRejectedValueOnce(new api.ApiError(500, null))
  await act(async () => latest.reload())
  expect(latest.loadError).toBeTruthy()
  getChat.mockResolvedValue(chat([]))
  await act(async () => latest.reload())
  expect(latest.loadError).toBeNull()
})

test('open state survives a remount and a throwing localStorage', async () => {
  const first = mount()
  await flush()
  await act(async () => latest.setOpen(true))
  expect(localStorage.getItem('tsumugi.assistant.open')).toBe('true')
  first.unmount()
  mount()
  await flush()
  expect(latest.open).toBe(true)
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
  mount()
  await flush()
  expect(latest.open).toBe(false)
  await act(async () => latest.setOpen(true))
  expect(latest.open).toBe(true)
})

function Focus() {
  useAssistantFocus({ line_id: 7 })
  return <Probe />
}

test('useAssistantFocus sets and clears the line id', async () => {
  function Page({ on }: { on: boolean }) {
    return on ? <Focus /> : <Probe />
  }
  const view = (on: boolean) => (
    <MemoryRouter initialEntries={['/p/dc5/lines']}>
      <AssistantProvider slug="dc5"><Page on={on} /></AssistantProvider>
    </MemoryRouter>
  )
  const { rerender } = render(view(true))
  await flush()
  expect(latest.context).toEqual({ page: 'Scripts', line_id: 7 })
  rerender(view(false))
  await flush()
  expect(latest.context).toEqual({ page: 'Scripts' })
})

test('a new tool row that wrote tells the page behind; reads, failures, old rows and the first read do not', async () => {
  const seen = vi.fn()
  function Page() {
    useAssistantChanges(seen)
    return <Probe />
  }
  getChat.mockResolvedValue(chat([msg(1, { role: 'tool', tool: 'add_glossary_entry', ok: true, writes: true })]))
  mount('dc5', '/p/dc5/reference', <Page />)
  await flush()
  expect(seen).not.toHaveBeenCalled() // the whole chat on load is history, not news

  const deltas: AssistantMessage[][] = [
    [msg(2, { role: 'tool', tool: 'search_lines', ok: true, writes: false })],
    [msg(3, { role: 'tool', tool: 'edit_line', ok: false, writes: true })],
    [msg(4, { role: 'tool', tool: 'add_glossary_entry', ok: true, writes: true })],
  ]
  for (const rows of deltas) {
    getChat.mockResolvedValue(chat(rows))
    await act(async () => latest.reload())
  }
  expect(seen).toHaveBeenCalledTimes(1)
  getChat.mockResolvedValue(chat([msg(4, { role: 'tool', tool: 'add_glossary_entry', ok: true, writes: true })], { last_id: 4 }))
  await act(async () => latest.reload())
  expect(seen).toHaveBeenCalledTimes(1) // a row already held is not news again
})

beforeEach(mountToaster)
