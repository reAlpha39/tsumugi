import { beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { CliRunners } from './CliRunners'
import { findToast, mountToaster } from '../../test/toast'

const FOOTNOTE =
  "A custom agent replaces the CLI's own system prompt with a short one, so the CLI works more like a plain model, which its provider's terms may not allow."

const agy = () => within(screen.getByRole('radiogroup', { name: 'agy' }))

beforeEach(() => mountToaster())

test('shows CLI default when agy has no saved value', () => {
  render(<CliRunners agent={{}} guard={{}} />)
  expect(screen.getByRole('heading', { name: 'CLI runners' })).toBeInTheDocument()
  expect(agy().getByRole('radio', { name: 'CLI default' })).toHaveAttribute('aria-checked', 'true')
  expect(agy().getByRole('radio', { name: 'Custom agent' })).toHaveAttribute('aria-checked', 'false')
  expect(screen.getByText(FOOTNOTE)).toBeInTheDocument()
})

test('picking Custom agent saves it', async () => {
  const put = vi.spyOn(api, 'putCliCustomAgent').mockResolvedValue({ cli_custom_agent: { agy: true } })
  render(<CliRunners agent={{ agy: false }} guard={{}} />)
  await userEvent.click(agy().getByRole('radio', { name: 'Custom agent' }))
  expect(put).toHaveBeenCalledTimes(1)
  expect(put).toHaveBeenCalledWith('agy', true)
  await waitFor(() => expect(agy().getByRole('radio', { name: 'Custom agent' })).toHaveAttribute('aria-checked', 'true'))
  expect(await findToast()).toHaveTextContent('Saved.')
})

test('a failed save goes back and shows a toast', async () => {
  vi.spyOn(api, 'putCliCustomAgent').mockRejectedValue(new api.ApiError(500, {}))
  render(<CliRunners agent={{}} guard={{}} />)
  await userEvent.click(agy().getByRole('radio', { name: 'Custom agent' }))
  expect(await findToast()).toHaveTextContent('Could not change the agent setting.')
  expect(agy().getByRole('radio', { name: 'CLI default' })).toHaveAttribute('aria-checked', 'true')
})

test('the switch is disabled while a save runs', async () => {
  const put = vi.spyOn(api, 'putCliCustomAgent').mockReturnValue(new Promise(() => {}))
  render(<CliRunners agent={{}} guard={{}} />)
  await userEvent.click(agy().getByRole('radio', { name: 'Custom agent' }))
  expect(agy().getByRole('radio', { name: 'Custom agent' })).toBeDisabled()
  expect(agy().getByRole('radio', { name: 'CLI default' })).toBeDisabled()
  await userEvent.click(agy().getByRole('radio', { name: 'CLI default' }))
  expect(put).toHaveBeenCalledTimes(1)
})

test('clicking the side already picked sends nothing', async () => {
  const put = vi.spyOn(api, 'putCliCustomAgent')
  render(<CliRunners agent={{ agy: true }} guard={{}} />)
  await userEvent.click(agy().getByRole('radio', { name: 'Custom agent' }))
  expect(put).not.toHaveBeenCalled()
})

const GUARD_NOTE =
  'The content guard keeps prompts with explicit words away from the CLI, retrying with less context and then sending them to the Fallback runner. It does not cover the assistant chat or agent extraction.'
const guard = (cli: string) => screen.getByRole('switch', { name: `Content guard for ${cli}` })

test('rows are agy then codex, each with the custom agent switch', () => {
  render(<CliRunners agent={{}} guard={{}} />)
  const rows = screen.getAllByRole('listitem')
  expect(rows.map((r) => r.querySelector('span')?.textContent)).toEqual(['agy', 'codex'])
  expect(within(rows[0]).getByRole('radiogroup', { name: 'agy' })).toBeInTheDocument()
  expect(within(rows[1]).getByRole('radiogroup', { name: 'codex' })).toBeInTheDocument()
})

test('picking Custom agent for codex saves it for codex only', async () => {
  const put = vi.spyOn(api, 'putCliCustomAgent').mockResolvedValue({ cli_custom_agent: { codex: true } })
  render(<CliRunners agent={{}} guard={{}} />)
  const codex = within(screen.getByRole('radiogroup', { name: 'codex' }))
  await userEvent.click(codex.getByRole('radio', { name: 'Custom agent' }))
  expect(put).toHaveBeenCalledWith('codex', true)
  await waitFor(() => expect(codex.getByRole('radio', { name: 'Custom agent' })).toHaveAttribute('aria-checked', 'true'))
  expect(agy().getByRole('radio', { name: 'CLI default' })).toHaveAttribute('aria-checked', 'true')
})

test('the content guard switch shows the saved value, off when missing', () => {
  render(<CliRunners agent={{}} guard={{ agy: true }} />)
  expect(guard('agy')).toHaveAttribute('aria-checked', 'true')
  expect(guard('codex')).toHaveAttribute('aria-checked', 'false')
})

test('turning the guard on sends putCliContentGuard("codex", true)', async () => {
  const put = vi.spyOn(api, 'putCliContentGuard').mockResolvedValue({ cli_content_guard: { codex: true } })
  render(<CliRunners agent={{}} guard={{}} />)
  await userEvent.click(guard('codex'))
  expect(put).toHaveBeenCalledWith('codex', true)
  await waitFor(() => expect(guard('codex')).toHaveAttribute('aria-checked', 'true'))
})

test('a failed guard save goes back and shows a toast', async () => {
  vi.spyOn(api, 'putCliContentGuard').mockRejectedValue(new api.ApiError(500, {}))
  render(<CliRunners agent={{}} guard={{}} />)
  await userEvent.click(guard('codex'))
  expect(await findToast()).toHaveTextContent('Could not change the content guard.')
  expect(guard('codex')).toHaveAttribute('aria-checked', 'false')
})

test('the footnote names what the guard does not cover', () => {
  render(<CliRunners agent={{}} guard={{}} />)
  expect(screen.getByText(GUARD_NOTE)).toBeInTheDocument()
})
