import { beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { AssistantProvider } from '../assistant/AssistantProvider'
import { AssistantContext, useAssistant, type AssistantApi } from '../assistant/assistantContext'
import * as api from '../../services/api'
import type { AssistantSettingsOut, RunnerView } from '../../types'
import { AssistantSettingsForm } from './AssistantSettingsForm'
import { findToast, mountToaster, toastTone } from '../../test/toast'

const apiRunner: RunnerView = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: true }
const batch: RunnerView = { ...apiRunner, name: 'bulk', batch: true }
const agy: RunnerView = { ...apiRunner, name: 'gemini', type: 'agy', base_url: null }
const runners = [apiRunner, batch, agy]

const groups = { run_control: true, setup_names: true, line_repair: true, line_edit: true, try_prompt: true, spot_check: true }
const value: AssistantSettingsOut = { runner: 'local', default_mode: 'approval', max_tool_calls: 12, groups, runner_ok: true }
const { runner_ok: _ok, ...body } = value

function renderForm(props: Partial<React.ComponentProps<typeof AssistantSettingsForm>> = {}, reload = () => {}) {
  const assistant = { reload } as AssistantApi
  return render(
    <AssistantContext.Provider value={assistant}>
      <AssistantSettingsForm value={value} runners={runners} onSaved={() => {}} {...props} />
    </AssistantContext.Provider>,
  )
}

const runnerSelect = () => screen.getByLabelText('Assistant runner')

function optionGroups(select: HTMLElement): [string, (string | null)[]][] {
  return [...select.querySelectorAll('optgroup')].map((g) => [
    g.label,
    [...g.querySelectorAll('option')].map((o) => o.textContent),
  ])
}

test('offers agy and still disables batch runners', () => {
  renderForm()
  const option = (name: string) => within(runnerSelect()).getByRole('option', { name }) as HTMLOptionElement
  expect(option('Off').disabled).toBe(false)
  expect(option('local').disabled).toBe(false)
  expect(option('bulk (batch)').disabled).toBe(true)
  expect(option('gemini').disabled).toBe(false)
  expect(runnerSelect()).toHaveValue('local')
})

test('groups runners by type and keeps batch runners disabled', () => {
  renderForm()
  expect(optionGroups(runnerSelect())).toEqual([['AGY', ['gemini']], ['API', ['bulk (batch)', 'local']]])
  expect((within(runnerSelect()).getByRole('option', { name: 'bulk (batch)' }) as HTMLOptionElement).disabled).toBe(true)
})

test('tags the chosen runner', async () => {
  renderForm({ value: { ...value, runner: 'gemini' } })
  expect(runnerSelect()).toHaveAccessibleDescription('AGY')
  await userEvent.selectOptions(runnerSelect(), '')
  expect(runnerSelect()).not.toHaveAccessibleDescription()
})

test('shows the agy notice only for an agy runner', async () => {
  renderForm()
  const notice = 'With an agy runner: agy runs with its own tools off (no shell, no files). The check fails if agy tries to use one.'
  expect(screen.queryByText(notice)).not.toBeInTheDocument()
  await userEvent.selectOptions(runnerSelect(), 'gemini')
  expect(screen.getByText(notice)).toBeInTheDocument()
  await userEvent.selectOptions(runnerSelect(), 'Off')
  expect(screen.queryByText(notice)).not.toBeInTheDocument()
})

test('Off saves runner null', async () => {
  const put = vi.spyOn(api, 'putAssistantSettings').mockResolvedValue({ ...value, runner: null })
  renderForm()
  await userEvent.selectOptions(runnerSelect(), 'Off')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(put).toHaveBeenCalledWith({ ...body, runner: null })
})

test('save sends the whole block and reports Saved', async () => {
  const put = vi.spyOn(api, 'putAssistantSettings').mockImplementation(async (b) => ({ ...b, runner_ok: true }))
  const onSaved = vi.fn()
  const reload = vi.fn()
  renderForm({ onSaved }, reload)
  await userEvent.click(screen.getByRole('radio', { name: 'Yolo' }))
  await userEvent.clear(screen.getByLabelText('Tool calls per message'))
  await userEvent.type(screen.getByLabelText('Tool calls per message'), '20')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(put).toHaveBeenCalledWith({ ...body, default_mode: 'yolo', max_tool_calls: 20 })
  expect(await findToast()).toHaveTextContent('Saved.')
  expect(onSaved).toHaveBeenCalledWith(expect.objectContaining({ default_mode: 'yolo', max_tool_calls: 20 }))
  expect(reload).toHaveBeenCalled()
})

test.each(['0', '31', '1.5', ''])('tool calls outside 1 to 30 cannot be saved: %j', async (text) => {
  const put = vi.spyOn(api, 'putAssistantSettings')
  renderForm()
  const field = screen.getByLabelText('Tool calls per message')
  await userEvent.clear(field)
  if (text) await userEvent.type(field, text)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Between 1 and 30.')
  expect(put).not.toHaveBeenCalled()
})

test('Read switch is on and cannot be turned off', () => {
  renderForm()
  const read = screen.getByRole('checkbox', { name: 'Read' })
  expect(read).toBeChecked()
  expect(read).toBeDisabled()
})

test('each group switch is saved', async () => {
  const put = vi.spyOn(api, 'putAssistantSettings').mockImplementation(async (b) => ({ ...b, runner_ok: true }))
  renderForm()
  const rows = [
    ['Run control', 'run_control'], ['Reference and names', 'setup_names'], ['Line repair', 'line_repair'],
    ['Line edit and approve', 'line_edit'], ['Try a prompt', 'try_prompt'], ['Spot-check', 'spot_check'],
  ] as const
  for (const [label] of rows) await userEvent.click(screen.getByRole('checkbox', { name: label }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(put).toHaveBeenCalledWith({
    ...body,
    groups: { run_control: false, setup_names: false, line_repair: false, line_edit: false, try_prompt: false, spot_check: false },
  })
  expect(screen.getByText(/Launch, Dump by playing, install and uninstall/)).toBeInTheDocument()
})

test('a gone runner shows the cannot-be-used note', () => {
  renderForm({ value: { ...value, runner: 'old', runner_ok: false } })
  expect(screen.getByRole('alert')).toHaveTextContent('The runner old cannot be used. Pick another.')
})

test('the cannot-be-used note goes once another runner is picked', async () => {
  renderForm({ value: { ...value, runner: 'old', runner_ok: false } })
  await userEvent.selectOptions(runnerSelect(), 'local')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('editing marks the section dirty and saving clears it', async () => {
  vi.spyOn(api, 'putAssistantSettings').mockImplementation(async (b) => ({ ...b, runner_ok: true }))
  const onDirtyChange = vi.fn()
  renderForm({ onDirtyChange })
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  await userEvent.click(screen.getByRole('radio', { name: 'Yolo' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await screen.findByText('Saved.')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test("a 422 shows the server's detail", async () => {
  vi.spyOn(api, 'putAssistantSettings').mockRejectedValue(new api.ApiError(422, { detail: 'unknown runner' }))
  renderForm()
  await userEvent.click(screen.getByRole('radio', { name: 'Yolo' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await findToast()).toHaveTextContent('unknown runner')
  expect(screen.queryByText('Saved')).not.toBeInTheDocument()
})

test("clear every project's chat asks, then says how many", async () => {
  const clear = vi.spyOn(api, 'clearAllChats').mockResolvedValue({ cleared: 7 })
  renderForm()
  await userEvent.click(screen.getByRole('button', { name: "Clear every project's chat" }))
  expect(clear).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Keep' }))
  expect(screen.queryByRole('button', { name: 'Clear' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: "Clear every project's chat" }))
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  expect(clear).toHaveBeenCalledTimes(1)
  expect(await screen.findByText('Cleared 7 messages.')).toBeInTheDocument()
})

test.each([[1, 'Cleared 1 message.', 'success'], [0, 'No messages to clear.', 'info']] as const)('clearing %i messages says so', async (cleared, text, tone) => {
  vi.spyOn(api, 'clearAllChats').mockResolvedValue({ cleared })
  renderForm()
  await userEvent.click(screen.getByRole('button', { name: "Clear every project's chat" }))
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  expect(await findToast()).toHaveTextContent(text)
  expect(toastTone()).toBe(tone)
})

test("clearing every chat reads the open project's chat again", async () => {
  vi.spyOn(api, 'clearAllChats').mockResolvedValue({ cleared: 2 })
  const reload = vi.fn()
  renderForm({}, reload)
  await userEvent.click(screen.getByRole('button', { name: "Clear every project's chat" }))
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  await screen.findByText('Cleared 2 messages.')
  expect(reload).toHaveBeenCalledTimes(1)
})

test("a failed clear-all does not read the chat", async () => {
  vi.spyOn(api, 'clearAllChats').mockRejectedValue(new api.ApiError(409, { detail: 'stop the turn first' }))
  const reload = vi.fn()
  renderForm({}, reload)
  await userEvent.click(screen.getByRole('button', { name: "Clear every project's chat" }))
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  await findToast()
  expect(reload).not.toHaveBeenCalled()
})

test("clearing every chat empties an open panel's rows", async () => {
  const row = { id: 1, role: 'user', kind: 'text', text: 'old question', tool_calls: null, card: null, context: null, summary: null, ok: null, tool: null, label: null, tokens_in: null, tokens_out: null, cost: null, model: null, created_at: '2026-10-29T00:00:00' } as const
  const chatOf = (messages: (typeof row)[], last_id: number | null) => ({
    messages, turn: { running: false }, card: null, mode: 'approval' as const, runner: { name: 'local', ok: true }, limits: { max_tool_calls: 10 }, last_id,
  })
  const getChat = vi.spyOn(api, 'getChat').mockResolvedValue(chatOf([row], 1))
  vi.spyOn(api, 'clearAllChats').mockResolvedValue({ cleared: 1 })
  function Rows() {
    return <p data-testid="rows">{useAssistant().messages.length}</p>
  }
  render(
    <MemoryRouter initialEntries={['/p/dc5/settings/assistant']}>
      <AssistantProvider slug="dc5">
        <Rows />
        <AssistantSettingsForm value={value} runners={runners} onSaved={() => {}} />
      </AssistantProvider>
    </MemoryRouter>,
  )
  await waitFor(() => expect(screen.getByTestId('rows')).toHaveTextContent('1'))
  getChat.mockResolvedValue(chatOf([], null)) // cleared, and nothing said since
  await userEvent.click(screen.getByRole('button', { name: "Clear every project's chat" }))
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  await waitFor(() => expect(screen.getByTestId('rows')).toHaveTextContent('0'))
})

test('clear all 409 says to stop the turn first', async () => {
  vi.spyOn(api, 'clearAllChats').mockRejectedValue(new api.ApiError(409, { detail: 'stop the turn first' }))
  renderForm()
  await userEvent.click(screen.getByRole('button', { name: "Clear every project's chat" }))
  await userEvent.click(screen.getByRole('button', { name: 'Clear' }))
  expect(await findToast()).toHaveTextContent('A turn is running in a project. Stop it first.')
})

beforeEach(mountToaster)

test('a codex runner is not offered', () => {
  render(<AssistantSettingsForm value={{ ...value, runner: null }} runners={[...runners, { ...agy, name: 'cx', type: 'codex' }]} onSaved={() => {}} />)
  expect(within(runnerSelect()).queryByRole('option', { name: 'cx' })).toBeNull()
})

test('the saved settings and the chats are two titled cards', () => {
  renderForm()
  const cards = screen.getAllByRole('region')
  expect(cards.map((card) => card.querySelector('h3')?.textContent)).toEqual(['Runner and rights', 'Chats'])
  expect(cards[0]).toContainElement(screen.getByRole('button', { name: 'Save' }))
  expect(cards[1]).toContainElement(screen.getByRole('button', { name: "Clear every project's chat" }))
})
