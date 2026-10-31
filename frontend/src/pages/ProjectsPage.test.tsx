import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { HostActionsContext } from '../context'
import * as api from '../services/api'
import { project } from '../test/factories'
import { ProjectsPage } from './ProjectsPage'

test('confirms permanent deletion, allows cancel, and removes the project after success', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'listProjects').mockResolvedValue([project()])
  const remove = vi.spyOn(api, 'deleteProject').mockResolvedValue(undefined)
  render(<MemoryRouter><HostActionsContext.Provider value><ProjectsPage /></HostActionsContext.Provider></MemoryRouter>)
  await user.click(await screen.findByRole('button', { name: 'Delete Sample' }))
  expect(screen.getByRole('alertdialog')).toHaveTextContent(/permanently delete/i)
  expect(screen.getByRole('alertdialog')).toHaveTextContent(/installed patch/i)
  await user.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(remove).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Delete Sample' }))
  await user.click(screen.getByRole('button', { name: 'Delete project' }))
  expect(remove).toHaveBeenCalledWith('s')
  expect(await screen.findByText(/No projects yet/)).toBeInTheDocument()
})

test('keeps the project and shows an error when deletion fails', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'listProjects').mockResolvedValue([project()])
  vi.spyOn(api, 'deleteProject').mockRejectedValue(new api.ApiError(409, { detail: 'a job is still running' }))
  render(<MemoryRouter><HostActionsContext.Provider value><ProjectsPage /></HostActionsContext.Provider></MemoryRouter>)
  await user.click(await screen.findByRole('button', { name: 'Delete Sample' }))
  await user.click(screen.getByRole('button', { name: 'Delete project' }))
  expect(await screen.findByText('a job is still running')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Sample' })).toBeInTheDocument()
})

test('requires host action access and keeps keyboard focus in the confirmation', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'listProjects').mockResolvedValue([project()])
  const view = render(<MemoryRouter><HostActionsContext.Provider value={false}><ProjectsPage /></HostActionsContext.Provider></MemoryRouter>)
  expect(await screen.findByRole('button', { name: 'Delete Sample' })).toBeDisabled()
  view.unmount()
  render(<MemoryRouter><HostActionsContext.Provider value><ProjectsPage /></HostActionsContext.Provider></MemoryRouter>)
  const trigger = await screen.findByRole('button', { name: 'Delete Sample' })
  await user.click(trigger)
  expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
  await user.tab({ shift: true })
  expect(screen.getByRole('button', { name: 'Delete project' })).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(trigger).toHaveFocus()
})

test('keeps focus inside while deletion is pending', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'listProjects').mockResolvedValue([project()])
  let finish!: () => void
  vi.spyOn(api, 'deleteProject').mockReturnValue(new Promise<void>((resolve) => { finish = resolve }))
  render(<MemoryRouter><HostActionsContext.Provider value><ProjectsPage /></HostActionsContext.Provider></MemoryRouter>)
  await user.click(await screen.findByRole('button', { name: 'Delete Sample' }))
  await user.click(screen.getByRole('button', { name: 'Delete project' }))
  expect(screen.getByRole('button', { name: 'Deleting…' })).toBeDisabled()
  await user.tab()
  expect(screen.getByRole('alertdialog')).toContainElement(document.activeElement)
  finish()
  expect(await screen.findByText(/No projects yet/)).toBeInTheDocument()
})

test('lists projects with progress, triage and last run, linking to the run page', async () => {
  const first = project({ total: 200, accepted: 50, reviewed: 5, approved: 10, needs_you: 7 })
  first.last_run = { id: 1, status: 'cancelled', created_at: '2026-10-20T10:00:00Z', finished_at: '2026-10-21T10:00:00Z' }
  vi.spyOn(api, 'listProjects').mockResolvedValue([first, { ...project(), id: 't', title: 'Other' }])
  render(
    <MemoryRouter>
      <ProjectsPage />
    </MemoryRouter>,
  )
  expect(await screen.findByRole('link', { name: 'Sample' })).toHaveAttribute('href', '/p/s/pipeline')
  expect(screen.getByText('65 of 200 done')).toBeInTheDocument() // your edits count as done too
  expect(screen.getByText('7')).toBeInTheDocument()
  expect(screen.getByText(/Stopped, 21 Oct 2026/)).toBeInTheDocument()
  expect(screen.getByText('Never')).toBeInTheDocument()
})

test('a last run that finished with errors says so, with the warning shape', async () => {
  const errors = project()
  errors.last_run = { id: 1, status: 'done_with_errors', created_at: '2026-10-20T10:00:00Z', finished_at: '2026-10-21T10:00:00Z' }
  vi.spyOn(api, 'listProjects').mockResolvedValue([errors])
  render(
    <MemoryRouter>
      <ProjectsPage />
    </MemoryRouter>,
  )
  const state = await screen.findByText(/Finished with errors, 21 Oct 2026/)
  expect(state.querySelector('svg')).toHaveClass('text-ochre-ink')
})

test('projects section is on a card and theme switch is present', async () => {
  vi.spyOn(api, 'listProjects').mockResolvedValue([project()])
  render(
    <MemoryRouter>
      <ProjectsPage />
    </MemoryRouter>,
  )
  const section = await screen.findByRole('region', { name: 'Projects' })
  expect(section).toHaveClass('rounded-card')
  expect(screen.getByRole('group', { name: 'Theme' })).toBeInTheDocument()
})

