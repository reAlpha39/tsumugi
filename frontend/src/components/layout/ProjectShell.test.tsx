import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { useShellRefresh } from '../../context'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import { ProjectShell } from './ProjectShell'

function Page() {
  const refresh = useShellRefresh()
  return <button onClick={refresh}>Refresh</button>
}

const shell = () =>
  render(
    <MemoryRouter initialEntries={['/p/s/needs-you']}>
      <Routes>
        <Route path="/p/:slug" element={<ProjectShell />}>
          <Route path="needs-you" element={<Page />} />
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
