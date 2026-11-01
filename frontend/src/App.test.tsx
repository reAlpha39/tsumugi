import { render, screen } from '@testing-library/react'
import { job, overview, project } from './test/factories'
import { createMemoryRouter, RouterProvider } from 'react-router'
import * as api from './services/api'
import * as session from './services/session'
import { appRoutes } from './router'

test('shows the Projects page at / under a data router', async () => {
  vi.spyOn(session, 'bootstrapSession').mockResolvedValue({ ok: true, isHost: false, hostActions: false })
  vi.spyOn(api, 'listProjects').mockResolvedValue([])

  const router = createMemoryRouter(appRoutes, { initialEntries: ['/'] })
  render(<RouterProvider router={router} />)

  expect(await screen.findByRole('heading', { name: 'Projects' })).toBeInTheDocument()
})

test('shows the open-link message when the session is refused', async () => {
  vi.spyOn(session, 'bootstrapSession').mockResolvedValue({ ok: false })

  const router = createMemoryRouter(appRoutes, { initialEntries: ['/'] })
  render(<RouterProvider router={router} />)

  expect(await screen.findByText(session.OPEN_LINK_MESSAGE)).toBeInTheDocument()
})

test('says it could not reach the server when the session call fails', async () => {
  vi.spyOn(session, 'bootstrapSession').mockRejectedValue(new Error('network error'))

  const router = createMemoryRouter(appRoutes, { initialEntries: ['/'] })
  render(<RouterProvider router={router} />)

  expect(await screen.findByText('Could not reach the server.')).toBeInTheDocument()
})

test('a project opens on its overview', async () => {
  vi.spyOn(session, 'bootstrapSession').mockResolvedValue({ ok: true, isHost: false, hostActions: false })
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'done' }))
  vi.spyOn(api, 'getChat').mockRejectedValue(new Error('no assistant'))

  const router = createMemoryRouter(appRoutes, { initialEntries: ['/p/s'] })
  render(<RouterProvider router={router} />)

  expect(await screen.findByRole('heading', { name: 'Overview' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/p/s/overview')
})
