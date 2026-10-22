import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { HostAccess } from './HostAccess'

const host = { bind_host: '0.0.0.0', port: 8765, workspace_root: 'C:/ws', locale_emulator_path: null }

test('regenerate token shows the new link, on the address the server runs at now', async () => {
  vi.spyOn(api, 'regenerateToken').mockResolvedValue({ token: 'new-tok' })
  // The saved port waits for a restart; this page was opened at jsdom's http://localhost:3000.
  render(<HostAccess host={{ bind_host: '0.0.0.0', port: 9000, workspace_root: 'C:/ws', locale_emulator_path: null }} />)
  await userEvent.click(screen.getByRole('button', { name: 'Regenerate token' }))
  const link = await screen.findByRole('link', { name: `http://${location.hostname}:${location.port}/?token=new-tok` })
  expect(link).toHaveAttribute('href', 'http://localhost:3000/?token=new-tok')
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
  expect(await screen.findByRole('alert')).toHaveTextContent('host only')
  expect(screen.queryByText(/token=/)).not.toBeInTheDocument()
})

test('saving sends every field, and an empty Locale Emulator path clears it', async () => {
  const put = vi.spyOn(api, 'putHostSettings').mockResolvedValue(host)
  render(<HostAccess host={{ ...host, locale_emulator_path: 'C:/LE' }} />)
  await userEvent.clear(screen.getByLabelText('Locale Emulator'))
  await userEvent.clear(screen.getByLabelText('Port'))
  await userEvent.type(screen.getByLabelText('Port'), '9000')
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(put).toHaveBeenCalledWith({ bind_host: '0.0.0.0', port: 9000, workspace_root: 'C:/ws', locale_emulator_path: null })
  expect(await screen.findByText(/Saved\. Takes effect after restart/)).toBeInTheDocument()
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
