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
  render(<CliRunners initial={{}} />)
  expect(screen.getByRole('heading', { name: 'CLI runners' })).toBeInTheDocument()
  expect(agy().getByRole('radio', { name: 'CLI default' })).toHaveAttribute('aria-checked', 'true')
  expect(agy().getByRole('radio', { name: 'Custom agent' })).toHaveAttribute('aria-checked', 'false')
  expect(screen.getByText(FOOTNOTE)).toBeInTheDocument()
})

test('picking Custom agent saves it', async () => {
  const put = vi.spyOn(api, 'putCliCustomAgent').mockResolvedValue({ cli_custom_agent: { agy: true } })
  render(<CliRunners initial={{ agy: false }} />)
  await userEvent.click(agy().getByRole('radio', { name: 'Custom agent' }))
  expect(put).toHaveBeenCalledTimes(1)
  expect(put).toHaveBeenCalledWith('agy', true)
  await waitFor(() => expect(agy().getByRole('radio', { name: 'Custom agent' })).toHaveAttribute('aria-checked', 'true'))
})

test('a failed save goes back and shows a toast', async () => {
  vi.spyOn(api, 'putCliCustomAgent').mockRejectedValue(new api.ApiError(500, {}))
  render(<CliRunners initial={{}} />)
  await userEvent.click(agy().getByRole('radio', { name: 'Custom agent' }))
  expect(await findToast()).toHaveTextContent('Could not change the agent setting.')
  expect(agy().getByRole('radio', { name: 'CLI default' })).toHaveAttribute('aria-checked', 'true')
})

test('the switch is disabled while a save runs', async () => {
  const put = vi.spyOn(api, 'putCliCustomAgent').mockReturnValue(new Promise(() => {}))
  render(<CliRunners initial={{}} />)
  await userEvent.click(agy().getByRole('radio', { name: 'Custom agent' }))
  expect(agy().getByRole('radio', { name: 'Custom agent' })).toBeDisabled()
  expect(agy().getByRole('radio', { name: 'CLI default' })).toBeDisabled()
  await userEvent.click(agy().getByRole('radio', { name: 'CLI default' }))
  expect(put).toHaveBeenCalledTimes(1)
})

test('clicking the side already picked sends nothing', async () => {
  const put = vi.spyOn(api, 'putCliCustomAgent')
  render(<CliRunners initial={{ agy: true }} />)
  await userEvent.click(agy().getByRole('radio', { name: 'Custom agent' }))
  expect(put).not.toHaveBeenCalled()
})
