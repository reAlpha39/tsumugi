import { beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { HostAccess } from './HostAccess'
import { findToast, mountToaster } from '../../test/toast'

const hostBody = { bind_host: '0.0.0.0', port: 8765, workspace_root: 'C:/ws', locale_emulator_path: null, agy_path: null, codex_path: null, user_tools_dir: null }
const host = { ...hostBody, lan_host_actions: false }

test('regenerate token shows the new link, on the address the server runs at now', async () => {
  vi.spyOn(api, 'regenerateToken').mockResolvedValue({ token: 'new-tok' })
  // The saved port waits for a restart; this page was opened at jsdom's http://localhost:3000.
  render(<HostAccess host={{ ...host, port: 9000 }} />)
  await userEvent.click(screen.getByRole('button', { name: 'Regenerate token' }))
  const link = await screen.findByRole('link', { name: `http://${location.hostname}:${location.port}/?token=new-tok` })
  expect(link).toHaveAttribute('href', 'http://localhost:3000/?token=new-tok')
  expect((await findToast()).textContent).toBe('New token made.') // never the token itself
})

test('regenerating warns first that every session ends, then says so after', async () => {
  vi.spyOn(api, 'regenerateToken').mockResolvedValue({ token: 't' })
  render(<HostAccess host={host} />)
  expect(screen.getByText(/ends every session, including this one/i)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Regenerate token' }))
  expect(await screen.findByText(/Every session has ended, including this one\. Open the new link\./)).toBeInTheDocument()
})

test('a failed regeneration shows the error and no link', async () => {
  vi.spyOn(api, 'regenerateToken').mockRejectedValue(new api.ApiError(403, { detail: 'host only' }))
  render(<HostAccess host={host} />)
  await userEvent.click(screen.getByRole('button', { name: 'Regenerate token' }))
  expect(await findToast()).toHaveTextContent('host only')
  expect(screen.queryByText(/token=/)).not.toBeInTheDocument()
})

test('saving sends every field, and an empty Locale Emulator, agy path and tools folder clear', async () => {
  const put = vi.spyOn(api, 'putHostSettings').mockResolvedValue(host)
  render(<HostAccess host={{ ...host, locale_emulator_path: 'C:/LE' }} />)
  await userEvent.clear(screen.getByLabelText('Locale Emulator'))
  await userEvent.clear(screen.getByLabelText('Port'))
  await userEvent.type(screen.getByLabelText('Port'), '9000')
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(put).toHaveBeenCalledWith({ ...hostBody, port: 9000 })
  expect(await screen.findByRole('status')).toHaveTextContent(/^Saved\.$/)
})

test('the agy path and the extra tools folder are saved with the rest, and shown as the server saved them', async () => {
  const put = vi.spyOn(api, 'putHostSettings').mockResolvedValue({ ...host, agy_path: 'C:/agy/agy.exe', user_tools_dir: 'D:/tools' })
  render(<HostAccess host={host} />)
  await userEvent.type(screen.getByLabelText('agy path'), ' C:/agy/agy.exe ')
  await userEvent.type(screen.getByLabelText('Extra tools folder'), 'D:/tools')
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(put).toHaveBeenCalledWith({ ...hostBody, agy_path: 'C:/agy/agy.exe', user_tools_dir: 'D:/tools' })
  expect(await screen.findByRole('status')).toHaveTextContent(/^Saved\.$/)
  expect(screen.getByLabelText('agy path')).toHaveValue('C:/agy/agy.exe')
  expect(screen.getByLabelText('Extra tools folder')).toHaveValue('D:/tools')
})

test('a saved agy path and tools folder are cleared by emptying them', async () => {
  const put = vi.spyOn(api, 'putHostSettings').mockResolvedValue(host)
  render(<HostAccess host={{ ...host, agy_path: 'C:/agy/agy.exe', user_tools_dir: 'D:/tools' }} />)
  expect(screen.getByLabelText('agy path')).toHaveValue('C:/agy/agy.exe')
  await userEvent.clear(screen.getByLabelText('agy path'))
  await userEvent.clear(screen.getByLabelText('Extra tools folder'))
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(put).toHaveBeenCalledWith(hostBody)
})

test('a port outside 1 to 65535 is not sent', async () => {
  const put = vi.spyOn(api, 'putHostSettings').mockResolvedValue(host)
  render(<HostAccess host={host} />)
  await userEvent.clear(screen.getByLabelText('Port'))
  await userEvent.type(screen.getByLabelText('Port'), '70000')
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(put).not.toHaveBeenCalled()
  expect(screen.getByRole('alert')).toHaveTextContent(/port/i)
})

test('the field grid has the responsive classes and container wrapper', () => {
  const { container } = render(<HostAccess host={host} />)
  const wrapper = container.querySelector('.\\@container')
  expect(wrapper).not.toBeNull()
  const grid = wrapper?.querySelector('.grid')
  expect(grid?.className).toContain('grid-cols-1')
  expect(grid?.className).toContain('@min-[560px]:grid-cols-2')
})

test('onDirtyChange follows the six fields against what was last saved', async () => {
  const onDirtyChange = vi.fn()
  vi.spyOn(api, 'putHostSettings').mockResolvedValue({ ...host, port: 9000 })
  render(<HostAccess host={host} onDirtyChange={onDirtyChange} />)

  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.clear(screen.getByLabelText('Port'))
  await userEvent.type(screen.getByLabelText('Port'), '9000')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)

  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(await screen.findByRole('status')).toHaveTextContent(/^Saved\.$/)
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.type(screen.getByLabelText('Bind host'), '1')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.keyboard('{Backspace}')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.type(screen.getByLabelText('Workspace root'), '/sub')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.keyboard('{Backspace}{Backspace}{Backspace}{Backspace}')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.type(screen.getByLabelText('Locale Emulator'), 'LE')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.clear(screen.getByLabelText('Locale Emulator'))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.type(screen.getByLabelText('agy path'), 'agy')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.clear(screen.getByLabelText('agy path'))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.type(screen.getByLabelText('Extra tools folder'), 'tools')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.clear(screen.getByLabelText('Extra tools folder'))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})


const RISK = 'Anyone with the access token can then create projects, set the game exe, install files into the game folder and start an agent that may download tools, from another device.'

test('the LAN host actions switch starts as saved and shows the risk', () => {
  render(<HostAccess host={host} />)
  expect(screen.getByRole('checkbox', { name: 'Allow host actions from the LAN' })).not.toBeChecked()
  expect(screen.getByText(RISK)).toBeInTheDocument()
})

test('ticking the switch saves at once, leaves the form clean and shows it checked', async () => {
  let resolve!: (h: typeof host) => void
  const put = vi.spyOn(api, 'putLanHostActions').mockReturnValue(new Promise((r) => (resolve = r)))
  const dirty = vi.fn()
  render(<HostAccess host={host} onDirtyChange={dirty} />)
  const box = screen.getByRole('checkbox', { name: 'Allow host actions from the LAN' })
  await userEvent.click(box)
  expect(put).toHaveBeenCalledWith(true)
  expect(box).toBeDisabled()
  resolve({ ...host, lan_host_actions: true })
  await waitFor(() => expect(box).toBeEnabled())
  expect(box).toBeChecked()
  expect(await findToast()).toHaveTextContent('Saved.')
  expect(dirty).not.toHaveBeenCalledWith(true)
})

test('a failed switch unticks again and shows the error', async () => {
  vi.spyOn(api, 'putLanHostActions').mockRejectedValue(new api.ApiError(403, { detail: 'host only' }))
  render(<HostAccess host={host} />)
  const box = screen.getByRole('checkbox', { name: 'Allow host actions from the LAN' })
  await userEvent.click(box)
  expect(await findToast()).toHaveTextContent('host only')
  expect(box).not.toBeChecked()
})

test('shows the agy path hint', () => {
  render(<HostAccess host={host} />)
  expect(screen.getByText('Full path to agy.exe, or agy if it is on PATH. AGY runners and Let an agent extract use it.')).toBeInTheDocument()
})

beforeEach(mountToaster)

test('the Codex path saves as codex_path, and an empty field sends null', async () => {
  const put = vi.spyOn(api, 'putHostSettings').mockResolvedValue({ ...host, codex_path: 'C:/codex/codex.exe' })
  render(<HostAccess host={host} />)
  await userEvent.type(screen.getByLabelText('Codex path'), 'C:/codex/codex.exe')
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(put).toHaveBeenCalledWith({ ...hostBody, codex_path: 'C:/codex/codex.exe' })
})

test('host settings, LAN access and the access token are three titled cards', () => {
  render(<HostAccess host={host} />)
  const cards = screen.getAllByRole('region')
  expect(cards.map((card) => card.querySelector('h3')?.textContent)).toEqual(['Host', 'LAN access', 'Access token'])
  expect(cards[0]).toContainElement(screen.getByRole('button', { name: 'Save host settings' }))
  expect(cards[1]).toContainElement(screen.getByLabelText('Allow host actions from the LAN'))
  expect(cards[2]).toContainElement(screen.getByRole('button', { name: 'Regenerate token' }))
})

test('only Bind host and Port say that they wait for a restart', () => {
  render(<HostAccess host={host} />)
  const note = screen.getByText('Bind host and port take effect after restart.')
  for (const name of ['Bind host', 'Port']) expect(screen.getByLabelText(name)).toHaveAccessibleDescription(note.textContent!)
  expect(screen.getByLabelText('Workspace root')).not.toHaveAccessibleDescription()
})

test('a saved workspace that differs is reported, and any other save is not', async () => {
  const onWorkspaceChange = vi.fn()
  const put = vi.spyOn(api, 'putHostSettings').mockResolvedValue({ ...host, agy_path: 'agy' })
  render(<HostAccess host={host} onWorkspaceChange={onWorkspaceChange} />)
  await userEvent.type(screen.getByLabelText('agy path'), 'agy')
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Saved.')
  expect(onWorkspaceChange).not.toHaveBeenCalled()

  put.mockResolvedValue({ ...host, workspace_root: 'D:/ws' })
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  await waitFor(() => expect(onWorkspaceChange).toHaveBeenCalledOnce())
})

test('a refused workspace shows the reason and stays unsaved', async () => {
  const onWorkspaceChange = vi.fn()
  const onDirtyChange = vi.fn()
  vi.spyOn(api, 'putHostSettings').mockRejectedValue(new api.ApiError(409, { detail: 'a job is queued, running or paused' }))
  render(<HostAccess host={host} onWorkspaceChange={onWorkspaceChange} onDirtyChange={onDirtyChange} />)
  await userEvent.type(screen.getByLabelText('Workspace root'), '2')
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(await findToast()).toHaveTextContent('a job is queued, running or paused')
  expect(onWorkspaceChange).not.toHaveBeenCalled()
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
})
