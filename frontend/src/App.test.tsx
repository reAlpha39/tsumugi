import { act, render, screen } from '@testing-library/react'
import { job, overview, project } from './test/factories'
import { createMemoryRouter, RouterProvider } from 'react-router'
import * as api from './services/api'
import * as session from './services/session'
import { appRoutes } from './router'
// Loaded with the test file: an on-demand import inside a test can outlast findBy on a busy machine.
import './pages/OverviewPage'
import './pages/ProjectsPage'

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

  expect(await screen.findByRole('region', { name: 'Scripts' })).toBeInTheDocument() // Overview's table, there only once loaded
  expect(router.state.location.pathname).toBe('/p/s/overview')
})

test('a project page reads its project while the session check is still pending', async () => {
  let answer: (value: session.Session) => void = () => undefined
  vi.spyOn(session, 'bootstrapSession').mockReturnValue(new Promise((resolve) => (answer = resolve)))
  const get = vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'done' }))
  vi.spyOn(api, 'getChat').mockRejectedValue(new Error('no assistant'))
  window.history.pushState({}, '', '/p/s/overview')
  try {
    render(<RouterProvider router={createMemoryRouter(appRoutes, { initialEntries: ['/p/s/overview'] })} />)
    expect(get).toHaveBeenCalledWith('s')
    answer({ ok: true, isHost: false, hostActions: false })
    expect(await screen.findByRole('region', { name: 'Scripts' })).toBeInTheDocument() // Overview's table, there only once loaded
    expect(get).toHaveBeenCalledTimes(1)
  } finally {
    window.history.pushState({}, '', '/')
  }
})

test('a project read primed for an address that opened no project page is not handed over later', async () => {
  vi.spyOn(session, 'bootstrapSession').mockResolvedValue({ ok: true, isHost: false, hostActions: false })
  const get = vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'done' }))
  vi.spyOn(api, 'getChat').mockRejectedValue(new Error('no assistant'))
  window.history.pushState({}, '', '/p/s/no-such-page')
  try {
    const router = createMemoryRouter(appRoutes, { initialEntries: ['/'] })
    vi.spyOn(api, 'listProjects').mockResolvedValue([])
    render(<RouterProvider router={router} />)
    expect(get).toHaveBeenCalledTimes(1)
    await screen.findByRole('heading', { name: 'Projects' })
    await act(async () => router.navigate('/p/s/overview'))
    expect(await screen.findByRole('region', { name: 'Scripts' })).toBeInTheDocument() // Overview's table, there only once loaded
    expect(get).toHaveBeenCalledTimes(2)
  } finally {
    window.history.pushState({}, '', '/')
  }
})

test('the router forgets ?token= once the session check has stripped it from the address bar', async () => {
  vi.spyOn(session, 'bootstrapSession').mockImplementation(async () => {
    window.history.replaceState(null, '', '/?page=2')
    return { ok: true, isHost: false, hostActions: false }
  })
  vi.spyOn(api, 'listProjects').mockResolvedValue([])
  window.history.pushState({}, '', '/?token=abc&page=2')
  try {
    const router = createMemoryRouter(appRoutes, { initialEntries: ['/?token=abc&page=2'] })
    render(<RouterProvider router={router} />)

    expect(await screen.findByRole('heading', { name: 'Projects' })).toBeInTheDocument()
    expect(router.state.location.search).toBe('?page=2')
  } finally {
    window.history.pushState({}, '', '/')
  }
})
