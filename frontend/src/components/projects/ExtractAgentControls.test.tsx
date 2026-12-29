import { beforeEach } from 'vitest'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { HostActionsContext } from '../../context'
import * as api from '../../services/api'
import type { RunnerView } from '../../types'
import { ExtractAgentControls } from './ExtractAgentControls'
import { findToast, mountToaster } from '../../test/toast'

const runner = (name: string, type: 'agy' | 'api'): RunnerView => ({ name, type, base_url: null, model: '', json_mode: false, max_concurrency: 1, chunk_size: 30, timeout_s: 60, reasoning: 'default', batch: false, has_key: false })
const runners = [runner('z-api', 'api'), runner('b-agy', 'agy'), runner('a-api', 'api'), runner('a-agy', 'agy')]
const props = { slug: 's', runners, runner: null, mode: 'approval' as const, disabled: false, onChanged: vi.fn() }
function show(overrides: Partial<Parameters<typeof ExtractAgentControls>[0]> = {}, hostActions = true) {
  return render(<HostActionsContext.Provider value={hostActions}><ExtractAgentControls {...props} {...overrides} /></HostActionsContext.Provider>)
}
beforeEach(() => vi.clearAllMocks())
function groups(select: HTMLElement): [string, (string | null)[]][] {
  return [...select.querySelectorAll('optgroup')].map((g) => [
    g.label,
    [...g.querySelectorAll('option')].map((o) => o.textContent),
  ])
}
test('lists agy (default) first, then agy runners, then API runners, by name', () => {
  show()
  expect(within(screen.getByRole('combobox', { name: /runner/i })).getAllByRole('option').map(o => o.textContent)).toEqual(['agy (default)', 'a-agy', 'b-agy', 'a-api', 'z-api'])
})
test('groups runners by type', () => {
  show()
  const select = screen.getByRole('combobox', { name: /runner/i })
  expect(groups(select)).toEqual([['AGY', ['a-agy', 'b-agy']], ['API', ['a-api', 'z-api']]])
  expect(within(select).getByRole('option', { name: 'agy (default)' }).parentElement).toBe(select)
})
test('tags the chosen runner', () => {
  const { rerender } = show({ runner: 'a-api' })
  expect(screen.getByRole('combobox')).toHaveAccessibleDescription('API')
  rerender(<HostActionsContext.Provider value><ExtractAgentControls {...props} runner={null} /></HostActionsContext.Provider>)
  expect(screen.getByRole('combobox')).not.toHaveAccessibleDescription()
})
test('no tag for a missing runner', () => {
  show({ runner: 'gone' })
  expect(screen.queryByText('AGY')).toBeNull()
  expect(screen.queryByText('API')).toBeNull()
  expect(screen.getByRole('combobox')).not.toHaveAccessibleDescription()
})
test('the tag dims while saving', () => {
  show({ runner: 'a-api', disabled: true })
  expect(screen.getByText('API', { selector: 'span' })).toHaveClass('opacity-50')
})
test('choosing a runner calls putExtractRunner and reports it', async () => {
  const save = vi.spyOn(api, 'putExtractRunner').mockResolvedValue({ runner: 'a-api' })
  show()
  await userEvent.selectOptions(screen.getByRole('combobox'), 'a-api')
  expect(save).toHaveBeenCalledWith('s', 'a-api')
  expect(props.onChanged).toHaveBeenCalledWith({ runner: 'a-api', mode: 'approval' })
})
test('choosing agy (default) sends null', async () => {
  const save = vi.spyOn(api, 'putExtractRunner').mockResolvedValue({ runner: null })
  show({ runner: 'a-api' })
  await userEvent.selectOptions(screen.getByRole('combobox'), '')
  expect(save).toHaveBeenCalledWith('s', null)
})
test('a saved runner missing from Settings shows "(missing)"', () => {
  show({ runner: 'gone' })
  expect(screen.getByRole('combobox')).toHaveValue('gone')
})
test('the mode switch hides for an agy runner and shows Approval and Yolo for an API runner', () => {
  const { rerender } = show({ runner: 'a-agy' })
  expect(screen.queryByRole('radio')).toBeNull()
  rerender(<HostActionsContext.Provider value><ExtractAgentControls {...props} runner="a-api" /></HostActionsContext.Provider>)
  expect(screen.getByRole('radio', { name: 'Approval' })).toBeChecked()
  expect(screen.getByRole('radio', { name: 'Yolo' })).toBeEnabled()
})
test('mode switch is disabled with the host-only note on a LAN device without host actions', () => {
  show({ runner: 'a-api' }, false)
  expect(screen.getByRole('radio', { name: 'Yolo' })).toBeDisabled()
  expect(screen.getByText(/Allow host actions from the LAN/)).toBeInTheDocument()
})
test('everything is disabled while an extract runs', () => {
  show({ runner: 'a-api', disabled: true })
  expect(screen.getByRole('combobox')).toBeDisabled()
  expect(screen.getByRole('radio', { name: 'Yolo' })).toBeDisabled()
})
test('a failed save shows its detail and keeps the old value', async () => {
  vi.spyOn(api, 'putExtractRunner').mockRejectedValue(new api.ApiError(409, { detail: 'an extract is running' }))
  show({ runner: 'a-api' })
  await userEvent.selectOptions(screen.getByRole('combobox'), 'b-agy')
  expect(await findToast()).toHaveTextContent('an extract is running')
  expect(screen.getByRole('combobox')).toHaveValue('a-api')
})
test('changing mode saves and reports the new mode', async () => {
  const save = vi.spyOn(api, 'putExtractMode').mockResolvedValue({ mode: 'yolo' })
  show({ runner: 'a-api' })
  await userEvent.click(screen.getByRole('radio', { name: 'Yolo' }))
  expect(save).toHaveBeenCalledWith('s', 'yolo')
  expect(props.onChanged).toHaveBeenCalledWith({ runner: 'a-api', mode: 'yolo' })
  expect(await findToast()).toHaveTextContent('Saved.')
})
test('a save finishing after switching projects does not report to the new project', async () => {
  let finish!: (value: { runner: string | null }) => void
  vi.spyOn(api, 'putExtractRunner').mockReturnValue(new Promise(resolve => { finish = resolve }))
  const changed = vi.fn()
  const { rerender } = show({ onChanged: changed })
  await userEvent.selectOptions(screen.getByRole('combobox'), 'a-api')
  rerender(<HostActionsContext.Provider value><ExtractAgentControls {...props} slug="other" onChanged={changed} /></HostActionsContext.Provider>)
  await act(async () => finish({ runner: 'a-api' }))
  await vi.waitFor(() => expect(screen.getByRole('combobox')).toBeEnabled())
  expect(changed).not.toHaveBeenCalled()
})

beforeEach(mountToaster)

test('a codex runner is not offered', () => {
  render(<ExtractAgentControls {...props} runners={[...runners, { ...runner('cx', 'agy'), type: 'codex' }]} />)
  expect(screen.queryByRole('option', { name: 'cx' })).toBeNull()
})
