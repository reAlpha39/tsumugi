import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { AssistantMessage, ChatState } from '../../types'
import { AssistantPanel } from './AssistantPanel'
import { AssistantProvider } from './AssistantProvider'
import { useAssistant, useAssistantFocus } from './assistantContext'

const msg = (id: number, over: Partial<AssistantMessage> = {}): AssistantMessage => ({
  id, role: 'assistant', kind: 'text', text: null, tool_calls: null, card: null, context: null, summary: null, ok: null,
  tool: null, label: null, tokens_in: null, tokens_out: null, cost: null, model: null, created_at: '2026-10-29T00:00:00', ...over,
})
const chat = (messages: AssistantMessage[] = [], over: Partial<ChatState> = {}): ChatState => ({
  messages, turn: { running: false }, card: null, mode: 'approval', runner: { name: 'r', ok: true },
  limits: { max_tool_calls: 10 }, last_id: messages.length ? Math.max(...messages.map((m) => m.id)) : null, ...over,
})
const pendingCard = (id: number) =>
  msg(id, { role: 'card', card: { tool_call_id: `c${id}`, tool: 't', args: {}, summary: 'Do it', reason: 'why', ask: 'mode', notice: null, diff: null, snapshot: {}, state: 'pending', outcome: null } })

function Focus({ line_id, job_id, file_id, proposal_id }: { line_id?: number; job_id?: number; file_id?: number; proposal_id?: number }) {
  useAssistantFocus({ line_id, job_id, file_id, proposal_id })
  return null
}
function Opener() {
  const { setOpen } = useAssistant()
  return <button onClick={() => setOpen(true)}>open assistant</button>
}
function Reload() {
  const { reload } = useAssistant()
  return <button onClick={reload}>reload</button>
}
const mount = (state: ChatState = chat(), path = '/p/dc5/lines', focus: Parameters<typeof Focus>[0] = {}) => {
  vi.spyOn(api, 'getChat').mockResolvedValue(state)
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AssistantProvider slug="dc5">
        <Focus {...focus} />
        <button>page</button>
        <Reload />
        <Opener />
        <AssistantPanel slug="dc5" />
      </AssistantProvider>
    </MemoryRouter>,
  )
}
const panel = () => screen.findByRole('dialog', { name: 'Assistant' })

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem('tsumugi.assistant.open', 'true')
})

test('nothing is drawn while closed or without a usable runner', async () => {
  localStorage.setItem('tsumugi.assistant.open', 'false')
  mount()
  await act(async () => {})
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('nothing is drawn when the runner is not ok', async () => {
  mount(chat([], { runner: { name: null, ok: false } }))
  await act(async () => {})
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('panel shows the context chip for Scripts and a line', async () => {
  mount(chat(), '/p/dc5/lines', { line_id: 1478, file_id: 9 })
  const dialog = await panel()
  expect(within(dialog).getByText('Looking at Scripts · #1478 · file 9')).toBeTruthy()
})

test('the assistant names the Overview page', async () => {
  mount(chat(), '/p/dc5/overview')
  expect(await screen.findByText('Looking at Overview')).toBeTruthy()
})

test('the context chip names a run', async () => {
  mount(chat(), '/p/dc5/pipeline', { job_id: 12 })
  expect(await screen.findByText('Looking at Pipeline · run #12')).toBeTruthy()
})

test('the context chip names a Setup proposal', async () => {
  mount(chat(), '/p/dc5/reference', { proposal_id: 26 })
  expect(await screen.findByText('Looking at Reference · proposal 26')).toBeTruthy()
})

test('Enter sends and Shift+Enter adds a line', async () => {
  const send = vi.spyOn(api, 'sendMessage').mockResolvedValue(chat())
  mount()
  const box = await screen.findByRole('textbox')
  await userEvent.type(box, 'one{Shift>}{Enter}{/Shift}two')
  expect(send).not.toHaveBeenCalled()
  expect((box as HTMLTextAreaElement).value).toBe('one\ntwo')
  await userEvent.keyboard('{Enter}')
  expect(send).toHaveBeenCalledWith('dc5', 'one\ntwo', { page: 'Scripts' }, 0)
  expect((box as HTMLTextAreaElement).value).toBe('')
  expect(box.getAttribute('maxlength')).toBe('4000')
})

test('a refused send keeps the typed text', async () => {
  vi.spyOn(api, 'sendMessage').mockRejectedValue(new api.ApiError(409, { detail: 'The assistant is still answering.' }))
  mount()
  const box = await screen.findByRole('textbox')
  await userEvent.type(box, 'keep me{Enter}')
  await screen.findByRole('alert')
  expect((box as HTMLTextAreaElement).value).toBe('keep me')
})

test('Enter does not send while another action is out', async () => {
  const send = vi.spyOn(api, 'sendMessage').mockResolvedValue(chat())
  let release: (c: ChatState) => void = () => {}
  vi.spyOn(api, 'putAssistantMode').mockReturnValue(new Promise(() => {}))
  vi.spyOn(api, 'answerCard').mockReturnValue(new Promise((r) => { release = r }))
  mount()
  const box = await screen.findByRole('textbox')
  await userEvent.type(box, 'hi')
  await userEvent.click(screen.getByRole('radio', { name: 'Yolo' }))
  await userEvent.type(box, '{Enter}')
  expect(send).not.toHaveBeenCalled()
  expect((box as HTMLTextAreaElement).value).toBe('hi')
  release(chat())
})

test('an empty message is not sent', async () => {
  const send = vi.spyOn(api, 'sendMessage').mockResolvedValue(chat())
  mount()
  await screen.findByRole('textbox')
  expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  await userEvent.keyboard('{Enter}')
  expect(send).not.toHaveBeenCalled()
})

test('Stop replaces Send while running and calls stop', async () => {
  const stop = vi.spyOn(api, 'stopTurn').mockResolvedValue(chat([msg(1, { kind: 'note', text: 'Stopped.' })]))
  mount(chat([msg(1, { role: 'user', text: 'go' })], { turn: { running: true } }))
  const stopButton = await screen.findByRole('button', { name: 'Stop' })
  expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()
  expect(screen.getByRole('textbox')).toBeDisabled()
  await userEvent.click(stopButton)
  expect(stop).toHaveBeenCalledWith('dc5', 1)
})

test('the second message is refused while running with the server\'s text', async () => {
  vi.spyOn(api, 'sendMessage').mockRejectedValue(new api.ApiError(409, { detail: 'The assistant is still answering.' }))
  mount()
  await userEvent.type(await screen.findByRole('textbox'), 'again{Enter}')
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toBe('The assistant is still answering.')
  expect(alert.className).toContain('text-crimson')
})

test('a failed read shows its error in crimson while the chat stays', async () => {
  mount(chat([msg(1, { text: 'still here' })]))
  await panel()
  vi.spyOn(api, 'getChat').mockRejectedValue(new api.ApiError(500, { detail: 'The server is down.' }))
  await userEvent.click(screen.getByRole('button', { name: 'reload' }))
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toBe('The server is down.')
  expect(alert.className).toContain('text-crimson')
  expect(screen.getByText('still here')).toBeTruthy()
})

test('Clear asks first and Keep leaves the chat', async () => {
  const clear = vi.spyOn(api, 'clearChat').mockResolvedValue(undefined)
  mount(chat([msg(1, { text: 'hello there' })]))
  await userEvent.click(await screen.findByRole('button', { name: 'Clear' }))
  expect(screen.getByText('Clear this chat? Actions already done stay in the Activity log and History.')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Keep' }))
  expect(clear).not.toHaveBeenCalled()
  expect(screen.queryByText(/Clear this chat/)).toBeNull()
  expect(screen.getByText('hello there')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  const confirm = screen.getByText(/Clear this chat/).parentElement as HTMLElement
  await userEvent.click(within(confirm).getByRole('button', { name: 'Clear' }))
  expect(clear).toHaveBeenCalledWith('dc5')
  await act(async () => {})
  expect(screen.queryByText(/Clear this chat/)).toBeNull()
})

test('Clear keeps its confirm open when the clear failed', async () => {
  vi.spyOn(api, 'clearChat').mockRejectedValue(new api.ApiError(409, { detail: 'A turn is running.' }))
  mount(chat([msg(1, { text: 'hello there' })]))
  await userEvent.click(await screen.findByRole('button', { name: 'Clear' }))
  const confirm = screen.getByText(/Clear this chat/).parentElement as HTMLElement
  await userEvent.click(within(confirm).getByRole('button', { name: 'Clear' }))
  expect((await screen.findByRole('alert')).textContent).toBe('A turn is running.')
  expect(screen.getByText(/Clear this chat/)).toBeTruthy()
})

test('the panel floats at the bottom right over the page', async () => {
  mount()
  const dialog = await panel()
  for (const cls of ['fixed', 'bottom-4', 'right-4', 'w-[380px]', 'h-[520px]']) expect(dialog.className).toContain(cls)
  expect(dialog.className).not.toMatch(/shrink-0|border-l|shadow/)
})

test('Clear is disabled while a turn runs', async () => {
  mount(chat([msg(1, { role: 'user', text: 'go' })], { turn: { running: true } }))
  expect(await screen.findByRole('button', { name: 'Clear' })).toBeDisabled()
})

test('mode switch puts the mode', async () => {
  const put = vi.spyOn(api, 'putAssistantMode').mockResolvedValue({ mode: 'yolo' })
  mount()
  const dialog = await panel()
  const group = within(dialog).getByRole('radiogroup', { name: 'Mode' })
  const approval = within(group).getByRole('radio', { name: 'Approval' })
  const yolo = within(group).getByRole('radio', { name: 'Yolo' })
  expect(approval).toBeChecked()
  expect(yolo).not.toBeChecked()
  await userEvent.click(yolo)
  expect(put).toHaveBeenCalledWith('dc5', 'yolo')
  expect(await within(group).findByRole('radio', { name: 'Yolo' })).toBeChecked()
  expect(yolo.className).toContain('bg-ochre-tint')
})

test('Esc inside the panel closes it, Esc on the page does not', async () => {
  mount()
  await panel()
  fireEvent.keyDown(screen.getByRole('button', { name: 'page' }), { key: 'Escape' })
  expect(screen.getByRole('dialog')).toBeTruthy()
  await userEvent.click(screen.getByRole('textbox'))
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(localStorage.getItem('tsumugi.assistant.open')).toBe('false')
})

test('the close button closes the panel', async () => {
  mount()
  await userEvent.click(await screen.findByRole('button', { name: 'Close assistant' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('waiting card note shows when a card is pending', async () => {
  mount(chat([pendingCard(2)], { card: pendingCard(2) }))
  expect(await screen.findByText('Sending declines the waiting card.')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Allow' })).toBeEnabled()
})

test('no waiting card note without a pending card', async () => {
  mount()
  await panel()
  expect(screen.queryByText('Sending declines the waiting card.')).toBeNull()
})

test('a card is disabled while a turn runs', async () => {
  mount(chat([pendingCard(2)], { card: pendingCard(2), turn: { running: true } }))
  expect(await screen.findByRole('button', { name: 'Allow' })).toBeDisabled()
})

test('Continue is clickable on the newest limit row only, and not while a turn runs', async () => {
  const limits = [msg(1, { kind: 'limit', text: 'first stop' }), msg(2, { role: 'user', text: 'continue' }), msg(3, { kind: 'limit', text: 'second stop' })]
  mount(chat(limits))
  await panel()
  const buttons = screen.getAllByRole('button', { name: 'Continue' })
  expect(buttons).toHaveLength(1)
  expect(buttons[0]).toBeEnabled()
  expect(buttons[0].closest('div')?.textContent).toContain('second stop')
})

test('Continue is disabled while a turn runs', async () => {
  mount(chat([msg(1, { kind: 'limit', text: 'stop' })], { turn: { running: true } }))
  expect(await screen.findByRole('button', { name: 'Continue' })).toBeDisabled()
})

test('opening the panel from the page puts the cursor in the message box', async () => {
  localStorage.setItem('tsumugi.assistant.open', 'false')
  mount()
  await act(async () => {})
  await userEvent.click(screen.getByRole('button', { name: 'open assistant' }))
  expect(await screen.findByRole('textbox')).toHaveFocus()
})

test('a panel that is open from before does not take focus on load', async () => {
  mount()
  expect(await screen.findByRole('textbox')).not.toHaveFocus()
})

test('a panel opened before the chat has loaded takes focus once it shows', async () => {
  localStorage.setItem('tsumugi.assistant.open', 'false')
  const loaded = Promise.withResolvers<ChatState>()
  vi.spyOn(api, 'getChat').mockReturnValue(loaded.promise)
  render(
    <MemoryRouter initialEntries={['/p/dc5/lines']}>
      <AssistantProvider slug="dc5">
        <Opener />
        <AssistantPanel slug="dc5" />
      </AssistantProvider>
    </MemoryRouter>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'open assistant' }))
  expect(screen.queryByRole('textbox')).toBeNull()
  await act(async () => loaded.resolve(chat()))
  expect(await screen.findByRole('textbox')).toHaveFocus()
})

test('a running turn shows its streamed answer with Writing', async () => {
  mount(chat([msg(1, { role: 'user', text: 'go' })], { turn: { running: true, partial: 'Checking the file' } }))
  await panel()
  expect(screen.getByText('Checking the file')).toBeTruthy()
  expect(screen.getByText('Writing')).toBeTruthy()
})

test('a running card shows its own progress, not Working', async () => {
  const running = { ...pendingCard(2), card: { ...pendingCard(2).card!, state: 'running' as const } }
  mount(chat([running], { turn: { running: true } }))
  await panel()
  expect(screen.getByText('Running')).toBeTruthy()
  expect(screen.queryByText('Working')).toBeNull()
})
