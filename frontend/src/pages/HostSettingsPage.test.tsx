import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { IsHostContext } from '../context'
import * as api from '../services/api'
import { project } from '../test/factories'
import { renderWithDataRouter } from '../test/dataRouter'
import { HostSettingsPage } from './HostSettingsPage'
import { ProjectsPage } from './ProjectsPage'

const host = { bind_host: '0.0.0.0', port: 8765, workspace_root: 'C:/typo', locale_emulator_path: null, agy_path: null, codex_path: null, user_tools_dir: null, lan_host_actions: false }

function mount(entry: string, isHost = true) {
  return renderWithDataRouter(
    <IsHostContext.Provider value={isHost}>
      <Routes>
        <Route path="/" element={<ProjectsPage />} />
        <Route path="/settings/access" element={<HostSettingsPage />} />
      </Routes>
    </IsHostContext.Provider>,
    entry,
  )
}

test('an empty workspace can be changed back without opening a project', async () => {
  const list = vi.spyOn(api, 'listProjects').mockResolvedValue([])
  vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [], host })
  const getProject = vi.spyOn(api, 'getProject')
  vi.spyOn(api, 'putHostSettings').mockResolvedValue({ ...host, workspace_root: 'C:/ws' })
  mount('/')
  await userEvent.click(await screen.findByRole('link', { name: 'Host and access' }))
  const field = await screen.findByLabelText('Workspace root')
  expect(field).toHaveValue('C:/typo')
  await userEvent.clear(field)
  await userEvent.type(field, 'C:/ws')
  list.mockResolvedValue([project()])
  await userEvent.click(screen.getByRole('button', { name: 'Save host settings' }))
  expect(await screen.findByText('Sample')).toBeInTheDocument()
  expect(getProject).not.toHaveBeenCalled()
})

test('another device sees why it cannot change them', async () => {
  vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [], host })
  mount('/settings/access', false)
  expect(await screen.findByText(/only on the machine that runs the server/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Workspace root')).not.toBeInTheDocument()
})

test('a failed read says so', async () => {
  vi.spyOn(api, 'getSettings').mockRejectedValue(new Error('down'))
  mount('/settings/access')
  expect(await screen.findByText('Could not load the settings.')).toBeInTheDocument()
})
