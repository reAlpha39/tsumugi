import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { IsHostContext } from '../context'
import * as api from '../services/api'
import { project } from '../test/factories'
import { SettingsPage } from './SettingsPage'

const settings = {
  runners: [{ name: 'local', type: 'api' as const, base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false }],
  host: { bind_host: '0.0.0.0', port: 8765, workspace_root: 'C:/ws', locale_emulator_path: null },
}

function renderSettings(isHost: boolean) {
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), parser_config: { boundary_tags: ['p'] }, style_guide: 'Be terse.' })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  return render(
    <IsHostContext.Provider value={isHost}>
      <SettingsPage slug="s" />
    </IsHostContext.Provider>,
  )
}

test('the host sees host and access, a LAN client sees why not', async () => {
  const { unmount } = renderSettings(true)
  expect(await screen.findByRole('button', { name: 'Regenerate token' })).toBeInTheDocument()
  unmount()
  renderSettings(false)
  expect(await screen.findByText(/only on the machine that runs the server/i)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Regenerate token' })).not.toBeInTheDocument()
})

test('the sections come in order', async () => {
  renderSettings(true)
  await screen.findByLabelText('Draft runner')
  const names = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
  expect(names).toEqual(['Pipeline', 'Runners', 'Text box', 'Style guide', 'Parser', 'Host and access'])
})

test('a failed load says so', async () => {
  vi.spyOn(api, 'getProject').mockRejectedValue(new api.ApiError(500, null))
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  render(<SettingsPage slug="s" />)
  expect(await screen.findByText('Could not load the settings.')).toBeInTheDocument()
})

test('invalid parser JSON is not sent', async () => {
  renderSettings(false)
  const box = await screen.findByLabelText('Parser settings')
  expect(box).toHaveValue(JSON.stringify({ boundary_tags: ['p'] }, null, 2))
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  await userEvent.clear(box)
  await userEvent.type(box, 'not json')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(upd).not.toHaveBeenCalled()
  expect(screen.getByRole('alert')).toHaveTextContent(/not valid JSON/i)
})

test('valid parser JSON is sent as an object', async () => {
  renderSettings(false)
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  const box = await screen.findByLabelText('Parser settings')
  await userEvent.clear(box)
  await userEvent.click(box)
  await userEvent.paste('{"boundary_tags": ["p", "cm"]}')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(upd).toHaveBeenCalledWith('s', { parser_config: { boundary_tags: ['p', 'cm'] } })
})

test('the text box size is sent as whole numbers', async () => {
  renderSettings(false)
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  const chars = await screen.findByLabelText('Characters per line')
  await userEvent.clear(chars)
  await userEvent.type(chars, '48')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  expect(upd).toHaveBeenCalledWith('s', { chars_per_line: 48, lines_per_box: 3 })
})

test('the style guide is saved', async () => {
  renderSettings(false)
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  const box = await screen.findByLabelText('Style guide')
  await userEvent.type(box, ' Keep honorifics.')
  await userEvent.click(screen.getByRole('button', { name: 'Save style guide' }))
  expect(upd).toHaveBeenCalledWith('s', { style_guide: 'Be terse. Keep honorifics.' })
})
