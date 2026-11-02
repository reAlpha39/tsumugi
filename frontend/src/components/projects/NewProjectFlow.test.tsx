import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { HostActionsContext, IsHostContext } from '../../context'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { project } from '../../test/factories'
import { NewProjectFlow } from './NewProjectFlow'

function renderFlow(isHost = true, hostActions = isHost) {
  return render(
    <IsHostContext.Provider value={isHost}>
      <HostActionsContext.Provider value={hostActions}>
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<NewProjectFlow />} />
          <Route path="/p/:slug/overview" element={<p>overview page</p>} />
        </Routes>
      </MemoryRouter>
      </HostActionsContext.Provider>
    </IsHostContext.Provider>,
  )
}

async function fillRequired() {
  await userEvent.type(screen.getByLabelText(/^title/i), 'Sample')
  await userEvent.type(screen.getByLabelText(/^game folder/i), 'C:/games/sample')
}

test('LAN client sees no create button', () => {
  renderFlow(false)
  expect(screen.getByText(/only on the PC running Game Translator/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /create project/i })).toBeNull()
  expect(screen.getByText(/Turn on Allow host actions from the LAN in Settings › Host and access on that machine to use it here\./)).toBeInTheDocument()
})

test('a LAN client with host actions on sees the form', () => {
  renderFlow(false, true)
  expect(screen.getByLabelText(/^game folder/i)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /create project/i })).toBeInTheDocument()
  expect(screen.queryByText(/Turn on Allow host actions/)).toBeNull()
})

test('the game folder help names no archive format, since the engine is not known yet', () => {
  renderFlow()
  expect(screen.getByText("The folder with the game's .exe and its data files")).toBeInTheDocument()
  expect(screen.queryByText(/\.xp3/)).toBeNull()
})

test('creates the project, imports, then opens the overview', async () => {
  const create = vi.spyOn(api, 'createProject').mockResolvedValue(project())
  const imp = vi
    .spyOn(api, 'importProject')
    .mockResolvedValue({ kept: 0, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false })
  renderFlow()
  await fillRequired()
  await userEvent.click(screen.getByRole('button', { name: /create project and import/i }))
  expect(await screen.findByText('overview page')).toBeInTheDocument()
  expect(create).toHaveBeenCalledWith({ title: 'Sample', game_path: 'C:/games/sample' })
  expect(imp).toHaveBeenCalledWith('s', undefined)
})

test('a failed import says the project exists and links to its game settings', async () => {
  vi.spyOn(api, 'createProject').mockResolvedValue(project())
  const message =
    "The game's raw scripts are encrypted. Get them with Dump by playing or Let an agent extract, or extract them with GARbro or KrkrExtract and set the extracted folder."
  vi.spyOn(api, 'getDump').mockResolvedValue({ running: false, started_at: null, scripts_seen: 0 }) // the host sees Dump by playing under the message
  vi.spyOn(api, 'importProject').mockRejectedValue(new ApiError(409, { detail: 'encrypted', message }))
  renderFlow()
  await fillRequired()
  await userEvent.click(screen.getByRole('button', { name: /create project and import/i }))
  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  expect(screen.getByText(/The project was created, but its raw scripts were not imported/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open its settings' })).toHaveAttribute('href', '/p/s/settings/game')
})

test('a 422 on create shows the detail and stays on the form', async () => {
  vi.spyOn(api, 'createProject').mockRejectedValue(new ApiError(422, { detail: 'no supported engine detected' }))
  renderFlow()
  await fillRequired()
  await userEvent.click(screen.getByRole('button', { name: /create project and import/i }))
  expect(await screen.findByText('no supported engine detected')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /create project and import/i })).toBeEnabled()
})
