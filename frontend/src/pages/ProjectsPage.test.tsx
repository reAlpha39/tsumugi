import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import * as api from '../services/api'
import { project } from '../test/factories'
import { ProjectsPage } from './ProjectsPage'

test('lists projects with progress, needs you and last run, linking to the run page', async () => {
  const first = project({ total: 200, accepted: 50, reviewed: 5, approved: 10, needs_you: 7 })
  first.last_run = { id: 1, status: 'cancelled', created_at: '2026-10-20T10:00:00Z', finished_at: '2026-10-21T10:00:00Z' }
  vi.spyOn(api, 'listProjects').mockResolvedValue([first, { ...project(), id: 't', title: 'Other' }])
  render(
    <MemoryRouter>
      <ProjectsPage />
    </MemoryRouter>,
  )
  expect(await screen.findByRole('link', { name: 'Sample' })).toHaveAttribute('href', '/p/s/run')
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

