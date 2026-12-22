import { beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { BaseStyleGuidePage } from './BaseStyleGuidePage'
import { findToast, mountToaster } from '../../test/toast'

const DEFAULT = 'Context: <Describe the game.> Translate every line.'
const custom = (text: string) => ({ text, default_text: DEFAULT, is_default: false })

function renderPage(saved = DEFAULT) {
  vi.spyOn(api, 'getBaseStyleGuide').mockResolvedValue({ text: saved, default_text: DEFAULT, is_default: saved === DEFAULT })
  render(<BaseStyleGuidePage />)
  return screen.findByRole('textbox', { name: 'Base style guide' })
}

afterEach(() => vi.restoreAllMocks())

test('loads the guide and keeps Restore default off while it is the default', async () => {
  expect(await renderPage()).toHaveValue(DEFAULT)
  expect(screen.getByRole('heading', { name: 'Base style guide' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Restore default' })).toBeDisabled()
})

test('saves the edited text and says so', async () => {
  const put = vi.spyOn(api, 'putBaseStyleGuide').mockResolvedValue(custom('Mine.'))
  const box = await renderPage()
  await userEvent.clear(box)
  await userEvent.type(box, 'Mine.')
  expect(screen.getByRole('button', { name: 'Restore default' })).toBeEnabled()
  await userEvent.click(screen.getByRole('button', { name: 'Save base style guide' }))
  expect(put).toHaveBeenCalledWith('Mine.')
  expect(await screen.findByRole('status')).toHaveTextContent('Saved')
  expect(screen.getByRole('status')).toHaveClass('text-muted')
})

test('Restore default sends null and shows the default text again', async () => {
  const put = vi.spyOn(api, 'putBaseStyleGuide').mockResolvedValue({ text: DEFAULT, default_text: DEFAULT, is_default: true })
  const box = await renderPage('Mine.')
  expect(box).toHaveValue('Mine.')
  await userEvent.click(screen.getByRole('button', { name: 'Restore default' }))
  expect(put).toHaveBeenCalledWith(null)
  expect(await screen.findByDisplayValue(DEFAULT)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Restore default' })).toBeDisabled()
})

test('shows the server message when the text is refused', async () => {
  vi.spyOn(api, 'putBaseStyleGuide').mockRejectedValue(new api.ApiError(422, { detail: 'the base style guide is over 6500 characters' }))
  await renderPage()
  await userEvent.type(screen.getByRole('textbox', { name: 'Base style guide' }), ' more')
  await userEvent.click(screen.getByRole('button', { name: 'Save base style guide' }))
  expect(await findToast()).toHaveTextContent('the base style guide is over 6500 characters')
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('says it could not load when the guide cannot be read', async () => {
  vi.spyOn(api, 'getBaseStyleGuide').mockRejectedValue(new Error('down'))
  render(<BaseStyleGuidePage />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the settings.')
})

beforeEach(mountToaster)
