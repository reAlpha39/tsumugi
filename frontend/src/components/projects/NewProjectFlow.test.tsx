import { beforeEach } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { HostActionsContext, IsHostContext } from '../../context'
import { NewProjectPage } from '../../pages/NewProjectPage'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { ev, job, project } from '../../test/factories'
import type { FileOut } from '../../types'
import { mountToaster } from '../../test/toast'

function renderFlow(isHost = true, hostActions = isHost) {
  return render(
    <IsHostContext.Provider value={isHost}>
      <HostActionsContext.Provider value={hostActions}>
        <MemoryRouter initialEntries={['/new']}>
          <Routes>
            <Route path="/new" element={<NewProjectPage />} />
            <Route path="/" element={<p>projects list</p>} />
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
  await userEvent.type(screen.getByLabelText('Game exe'), 'game.exe')
}

const create = () => userEvent.click(screen.getByRole('button', { name: 'Create project' }))
const step = (title: string) => within(screen.getByRole('heading', { name: title }).closest('li')!)
const files = (n: number) => Array.from({ length: n }, (_, i) => ({ id: i })) as unknown as FileOut[]
const summary = { kept: 0, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false }
const encrypted = new ApiError(409, { detail: 'encrypted', message: 'The scripts are encrypted. Get them first.' })

test('LAN client sees no create button', () => {
  renderFlow(false)
  expect(screen.getByText(/only on the PC running Game Translator/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /create project/i })).toBeNull()
  expect(screen.queryByRole('list')).toBeNull()
  expect(screen.getByText(/Turn on Allow host actions from the LAN in Settings › Host and access on that machine to use it here\./)).toBeInTheDocument()
})

test('a LAN client with host actions on sees the form', () => {
  renderFlow(false, true)
  expect(screen.getByLabelText(/^game folder/i)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Create project' })).toBeInTheDocument()
  expect(screen.queryByText(/Turn on Allow host actions/)).toBeNull()
})

test('the page has a breadcrumb back to the list and a Cancel that goes there too', async () => {
  renderFlow()
  expect(screen.getByRole('link', { name: 'Projects' })).toHaveAttribute('href', '/')
  await userEvent.click(screen.getByRole('link', { name: 'Cancel' }))
  expect(screen.getByText('projects list')).toBeInTheDocument()
})

test('the game folder help names no archive format, since the engine is not known yet', () => {
  renderFlow()
  expect(screen.getByText("The folder with the game's .exe and its archives. Your game files are never changed.")).toBeInTheDocument()
  expect(screen.queryByText(/\.xp3/)).toBeNull()
})

test('the game exe is visible and the raw scripts folder sits under More options', () => {
  renderFlow()
  const details = screen.getByText('More options').closest('details')!
  expect(within(details).getByLabelText('Raw scripts folder')).toHaveAttribute('placeholder', 'Leave empty to get them in the next step')
  expect(screen.getByLabelText('Game exe')).toBeVisible()
  expect(within(details).queryByLabelText('Game exe')).toBeNull()
})

test('the game exe is required before project creation', async () => {
  const created = vi.spyOn(api, 'createProject')
  renderFlow()
  await userEvent.type(screen.getByLabelText(/^title/i), 'Sample')
  await userEvent.type(screen.getByLabelText(/^game folder/i), 'C:/games/sample')
  await create()
  expect(screen.getByLabelText('Game exe')).toBeInvalid()
  expect(created).not.toHaveBeenCalled()
  await userEvent.type(screen.getByLabelText('Game exe'), '   ')
  await create()
  expect(screen.getByRole('alert')).toHaveTextContent('Enter the game exe')
  expect(created).not.toHaveBeenCalled()
})

test('before create, steps 2 and 3 wait', () => {
  renderFlow()
  expect(step('Get the raw scripts').getByText('Not started')).toBeInTheDocument()
  expect(step('Open the project').getByText('Ready once the raw scripts are imported.')).toBeInTheDocument()
})

test('a Kirikiri import shows Open project and does not leave', async () => {
  const created = vi.spyOn(api, 'createProject').mockResolvedValue(project({}, { extracted_dir: 'D:/scripts' }))
  const imp = vi.spyOn(api, 'importProject').mockResolvedValue(summary)
  vi.spyOn(api, 'getProject').mockResolvedValue(project({ total: 29382 }))
  vi.spyOn(api, 'getFiles').mockResolvedValue(files(283))
  renderFlow()
  await fillRequired()
  await create()
  expect(await screen.findByText('29,382 lines')).toBeInTheDocument()
  expect(screen.getByText('from 283 files')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open project' })).toHaveAttribute('href', '/p/s/overview')
  expect(screen.getByRole('link', { name: 'Back to projects' })).toHaveAttribute('href', '/')
  expect(screen.queryByText('overview page')).not.toBeInTheDocument()
  expect(created).toHaveBeenCalledWith({ title: 'Sample', game_path: 'C:/games/sample', game_exe: 'game.exe' })
  expect(imp).toHaveBeenCalledWith('s', undefined)
  expect(step('Get the raw scripts').getByText('Done')).toBeInTheDocument()
  expect(screen.getByText('Project created.')).toBeInTheDocument()
})

test('step 3 keeps Open project when the project cannot be loaded', async () => {
  vi.spyOn(api, 'createProject').mockResolvedValue(project({}, { extracted_dir: 'D:/scripts' }))
  vi.spyOn(api, 'importProject').mockResolvedValue(summary)
  vi.spyOn(api, 'getProject').mockRejectedValue(new Error('down'))
  vi.spyOn(api, 'getFiles').mockResolvedValue([])
  renderFlow()
  await fillRequired()
  await create()
  expect(await screen.findByText('Could not load the project.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open project' })).toBeInTheDocument()
})

test('step 1 folds to the title, engine and folder after create', async () => {
  vi.spyOn(api, 'createProject').mockResolvedValue(project({}, { extracted_dir: 'D:/scripts' }))
  vi.spyOn(api, 'importProject').mockReturnValue(new Promise(() => {}))
  renderFlow()
  await fillRequired()
  await create()
  const first = step('Point at the game')
  expect(await first.findByText('Sample')).toBeInTheDocument()
  expect(first.getByText('Kirikiri')).toBeInTheDocument()
  expect(first.getByText('C:/games/sample')).toBeInTheDocument()
  expect(first.getByRole('link', { name: 'Edit game paths' })).toHaveAttribute('href', '/p/s/settings/game')
  expect(first.getByText('Done')).toBeInTheDocument()
  expect(screen.queryByLabelText(/^game folder/i)).toBeNull()
})

test('a failed Kirikiri import shows the failure step with Delete project…', async () => {
  vi.spyOn(api, 'createProject').mockResolvedValue(project({}, { extracted_dir: 'D:/scripts' }))
  vi.spyOn(api, 'getDump').mockResolvedValue({ running: false, started_at: null, scripts_seen: 0 })
  vi.spyOn(api, 'importProject').mockRejectedValue(encrypted)
  renderFlow()
  await fillRequired()
  await create()
  expect(await screen.findByText('The project s was created, but it has no lines yet.')).toBeInTheDocument()
  expect(screen.getByText(/Try another way above\. You can also leave now/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open project anyway' })).toHaveAttribute('href', '/p/s/overview')
  expect(screen.getByRole('button', { name: 'Delete project…' })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Open project' })).toBeNull()
  expect(step('Get the raw scripts').getByText('Failed')).toBeInTheDocument()
  expect(screen.queryByText(/Open its settings/)).toBeNull()
})

test('Delete project… deletes and goes back to the list', async () => {
  vi.spyOn(api, 'createProject').mockResolvedValue(project({}, { extracted_dir: 'D:/scripts' }))
  vi.spyOn(api, 'getDump').mockResolvedValue({ running: false, started_at: null, scripts_seen: 0 })
  vi.spyOn(api, 'importProject').mockRejectedValue(encrypted)
  const del = vi.spyOn(api, 'deleteProject').mockResolvedValue(undefined as never)
  renderFlow()
  await fillRequired()
  await create()
  await userEvent.click(await screen.findByRole('button', { name: 'Delete project…' }))
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete project' }))
  expect(del).toHaveBeenCalledWith('s')
  expect(await screen.findByText('projects list')).toBeInTheDocument()
})

test('a 422 on create shows the detail and stays on the form', async () => {
  vi.spyOn(api, 'createProject').mockRejectedValue(new ApiError(422, { detail: 'no supported engine detected' }))
  renderFlow()
  await fillRequired()
  await create()
  expect(await screen.findByText('no supported engine detected')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Create project' })).toBeEnabled()
})

/** A BGI project created and Extract with bundled tools started as job 7; the test sends what the stream says. */
async function startBgi(engine = 'bgi') {
  vi.spyOn(api, 'createProject').mockResolvedValue(project({}, { id: 'b', engine }))
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: null, mode: 'approval', approval: null })
  vi.spyOn(api, 'getDump').mockResolvedValue({ running: false, started_at: null, scripts_seen: 0 })
  const start = vi.spyOn(api, 'startCxdecExtract').mockResolvedValue({ job_id: 7 })
  const imp = vi.spyOn(api, 'importProject')
  let stream!: Parameters<typeof api.openJobStream>[3]
  vi.spyOn(api, 'openJobStream').mockImplementation((_slug, _id, _after, handlers) => { stream = handlers; return () => {} })
  renderFlow()
  await fillRequired()
  await create()
  await screen.findByText(/The bundled tools are working/)
  return { start, imp, stream: () => stream }
}

test.each(['bgi', 'yuris', 'siglus', 'kirikiri'])('a new %s project starts Extract with bundled tools by itself', async (engine) => {
  const { start, imp } = await startBgi(engine)
  expect(start).toHaveBeenCalledTimes(1)
  expect(start).toHaveBeenCalledWith('b')
  expect(imp).not.toHaveBeenCalled()
  expect(screen.queryByText(/were not imported/)).not.toBeInTheDocument()
  expect(step('Get the raw scripts').getByText('Current step')).toBeInTheDocument()
})

test('a BGI extraction that fails shows the failure, and a later import shows Open project', async () => {
  const { stream } = await startBgi()
  vi.spyOn(api, 'getProject').mockResolvedValue(project({ total: 5 }, { id: 'b', engine: 'bgi' }))
  vi.spyOn(api, 'getFiles').mockResolvedValue(files(2))
  act(() => {
    stream().onLog(ev({ id: 5, stage: 'extract', kind: 'error', message: 'No story script could be extracted.' }))
    stream().onJob(job({ id: 7, stage: 'extract', status: 'failed', finished_at: '2026-10-22T15:00:00Z' }))
  })
  expect(screen.getByText('The project b was created, but it has no lines yet.')).toBeInTheDocument()
  vi.mocked(api.startCxdecExtract).mockResolvedValue({ job_id: 8 })
  await userEvent.click(screen.getByRole('button', { name: 'Extract with bundled tools' }))
  await screen.findByText(/The bundled tools are working/)
  act(() => {
    stream().onLog(ev({ id: 9, stage: 'extract', kind: 'info', data: summary }))
    stream().onJob(job({ id: 8, stage: 'extract', status: 'done', finished_at: '2026-10-22T15:05:00Z' }))
  })
  expect(await screen.findByRole('link', { name: 'Open project' })).toHaveAttribute('href', '/p/b/overview')
  expect(screen.queryByText(/has no lines yet/)).toBeNull()
  expect(screen.queryByText('overview page')).toBeNull()
})

test('unreadable scripts are listed once with the extraction result', async () => {
  const { stream } = await startBgi()
  vi.spyOn(api, 'getProject').mockResolvedValue(project({ total: 5 }, { id: 'b', engine: 'bgi' }))
  vi.spyOn(api, 'getFiles').mockResolvedValue(files(2))
  act(() => {
    stream().onLog(ev({ id: 5, stage: 'extract', kind: 'info', data: { ...summary, unreadable: ['broken_01'] } }))
    stream().onJob(job({ id: 7, stage: 'extract', status: 'done', finished_at: '2026-10-22T15:00:00Z' }))
  })
  const second = step('Get the raw scripts')
  expect(await second.findByText(/1 script could not be read/)).toBeInTheDocument()
  expect(second.getByText('broken_01')).toBeInTheDocument()
  expect(screen.getAllByText(/1 script could not be read/)).toHaveLength(1)
  expect(step('Open the project').getByRole('link', { name: 'Open project' })).toBeInTheDocument()
  expect(screen.queryByText('overview page')).toBeNull()
})

test('after Create, focus moves to the heading of step 2', async () => {
  vi.spyOn(api, 'createProject').mockResolvedValue(project())
  vi.spyOn(api, 'importProject').mockReturnValue(new Promise(() => {}))
  renderFlow()
  await fillRequired()
  await create()
  const heading = await screen.findByRole('heading', { name: 'Get the raw scripts' })
  await waitFor(() => expect(heading).toHaveFocus())
})

beforeEach(mountToaster)
