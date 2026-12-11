import { useContext } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import { EngineContext, useShellRefresh } from '../../context'
import * as api from '../../services/api'
import { job, project } from '../../test/factories'
import { primeProjectFromUrl } from '../../services/projectPrefetch'
import { ProjectShell } from './ProjectShell'

beforeEach(() => {
  vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
})

function Page() {
  const refresh = useShellRefresh()
  return <button onClick={refresh}>Refresh</button>
}

const shell = () =>
  render(
    <MemoryRouter initialEntries={['/p/s/triage']}>
      <Routes>
        <Route path="/p/:slug" element={<ProjectShell />}>
          <Route path="triage" element={<Page />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )

test('a page can refresh the rail counts', async () => {
  const get = vi.spyOn(api, 'getProject').mockResolvedValueOnce(project({ needs_you: 5 }))
  shell()
  expect(await screen.findByText('5')).toBeInTheDocument()
  get.mockResolvedValue(project({ needs_you: 4 }))
  await userEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect(await screen.findByText('4')).toBeInTheDocument()
})

test('a failed refresh keeps showing the project', async () => {
  const get = vi.spyOn(api, 'getProject').mockResolvedValueOnce(project({ needs_you: 5 }))
  shell()
  await screen.findByText('5')
  get.mockRejectedValue(new api.ApiError(500, null))
  await userEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  await waitFor(() => expect(get).toHaveBeenCalledTimes(2))
  expect(screen.getByText('5')).toBeInTheDocument()
  expect(screen.queryByText('Could not load the project.')).not.toBeInTheDocument()
})

test('a 401 on refresh replaces the project on screen', async () => {
  const get = vi.spyOn(api, 'getProject').mockResolvedValueOnce(project({ needs_you: 5 }))
  shell()
  await screen.findByText('5')
  get.mockRejectedValue(new api.ApiError(401, null))
  await userEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect(await screen.findByText(/Open the link printed by start.bat/)).toBeInTheDocument()
  expect(screen.queryByText('5')).not.toBeInTheDocument()
})

function GoToOther() {
  const navigate = useNavigate()
  return <button onClick={() => navigate('/p/u/triage')}>Go</button>
}

test("another project does not show the previous project's error", async () => {
  vi.spyOn(api, 'getProject')
    .mockRejectedValueOnce(new api.ApiError(500, null))
    .mockReturnValue(new Promise(() => {}))
  render(
    <MemoryRouter initialEntries={['/p/s/triage']}>
      <GoToOther />
      <Routes>
        <Route path="/p/:slug" element={<ProjectShell />}>
          <Route path="triage" element={<Page />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByText('Could not load the project.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Go' }))
  expect(screen.queryByText('Could not load the project.')).not.toBeInTheDocument()
})

test('shows the error when there is no project yet', async () => {
  vi.spyOn(api, 'getProject').mockRejectedValue(new api.ApiError(404, null))
  shell()
  expect(await screen.findByText('Project not found.')).toBeInTheDocument()
})

test('a 401 asks for the link from start.bat', async () => {
  vi.spyOn(api, 'getProject').mockRejectedValue(new api.ApiError(401, null))
  shell()
  expect(await screen.findByText(/Open the link printed by start.bat/)).toBeInTheDocument()
})

test('renders the run card when a job is running', async () => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(
    job({
      status: 'running',
      stage: 'draft',
      stats: { lines_processed: 10, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null },
      files: [{ file_id: 1, path: 'a.ks', total: 100, processed: 10 }],
    }),
  )
  shell()
  expect(await screen.findByRole('progressbar', { name: 'Run progress' })).toBeInTheDocument()
})

test('renders main with bg-paper', async () => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  const { container } = shell()
  await screen.findByRole('button', { name: 'Refresh' })
  const main = container.querySelector('main')
  expect(main).toHaveClass('bg-paper')
})

test('the open assistant panel floats and leaves the page its width', async () => {
  localStorage.setItem('tsumugi.assistant.open', 'true')
  vi.spyOn(api, 'getProject').mockResolvedValue(project({ needs_you: 1 }))
  vi.spyOn(api, 'getChat').mockResolvedValue({
    messages: [], turn: { running: false }, card: null, mode: 'approval', runner: { name: 'r', ok: true },
    limits: { max_tool_calls: 10 }, last_id: null,
  })
  const { container } = shell()
  const dialog = await screen.findByRole('dialog', { name: 'Assistant' })
  const main = container.querySelector('main') as HTMLElement
  expect(main.className).toBe('min-w-0 flex-1 overflow-auto bg-paper')
  expect(main.contains(dialog)).toBe(false)
  expect(dialog.className).toContain('fixed')
  localStorage.clear()
})

test("a draft typed for one project is not kept for another", async () => {
  localStorage.setItem('tsumugi.assistant.open', 'true')
  vi.spyOn(api, 'getProject').mockImplementation(async (slug) => project({}, { id: slug }))
  vi.spyOn(api, 'getChat').mockResolvedValue({
    messages: [], turn: { running: false }, card: null, mode: 'approval', runner: { name: 'r', ok: true },
    limits: { max_tool_calls: 10 }, last_id: null,
  })
  render(
    <MemoryRouter initialEntries={['/p/s/triage']}>
      <GoToOther />
      <Routes>
        <Route path="/p/:slug" element={<ProjectShell />}>
          <Route path="triage" element={<Page />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
  await userEvent.type(await screen.findByRole('textbox', { name: 'Message' }), 'for s only')
  await userEvent.click(screen.getByRole('button', { name: 'Go' }))
  expect(await screen.findByRole('textbox', { name: 'Message' })).toHaveValue('')
  localStorage.clear()
})

test('the shell hands its pages the project engine, so engine-specific copy follows the project', async () => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { engine: 'bgi' }))
  render(
    <MemoryRouter initialEntries={['/p/s/triage']}>
      <Routes>
        <Route path="/p/:slug" element={<ProjectShell />}>
          <Route path="triage" element={<EngineName />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
  expect(await screen.findByText('engine: bgi')).toBeInTheDocument()
})

function EngineName() {
  return <p>{`engine: ${useContext(EngineContext)}`}</p>
}

test('the shell takes the project read started before the session check, instead of reading again', async () => {
  const get = vi.spyOn(api, 'getProject').mockResolvedValue(project({ needs_you: 7 }))
  primeProjectFromUrl('/p/s/triage', '')
  expect(get).toHaveBeenCalledTimes(1)
  shell()
  expect(await screen.findByText('7')).toBeInTheDocument()
  expect(get).toHaveBeenCalledTimes(1)
})
