import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import * as api from '../services/api'
import { overview } from '../test/factories'
import { OverviewPage } from './OverviewPage'

const renderPage = () =>
  render(
    <MemoryRouter>
      <OverviewPage slug="s" />
    </MemoryRouter>,
  )

test('shows the title and the Progress card once loaded', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  renderPage()
  expect(await screen.findByRole('region', { name: 'Progress' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1, name: 'Overview' })).toBeInTheDocument()
  expect(screen.getByText('8 of 10 lines')).toBeInTheDocument()
})

test('the page shows an error when the first load fails', async () => {
  vi.spyOn(api, 'getOverview').mockRejectedValue(new Error('offline'))
  renderPage()
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the overview.')
})

test('the page shows both cards in a container-query grid', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview({ waiting: [{ kind: 'triage', count: 2, reason: null }] }))
  renderPage()
  const waiting = await screen.findByRole('region', { name: 'Waiting for you' })
  const last = screen.getByRole('region', { name: 'Last run' })
  expect(waiting.parentElement).toBe(last.parentElement)
  expect(waiting.parentElement?.className).toContain('@min-[860px]:grid-cols-2')
  expect(screen.getByText('No runs yet.')).toBeInTheDocument()
})

test('the Usage card sits below the grid and shows the totals', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  renderPage()
  const usage = await screen.findByRole('region', { name: 'Usage' })
  const last = screen.getByRole('region', { name: 'Last run' })
  const grid = last.parentElement as HTMLElement
  expect(grid.nextElementSibling).toBe(usage)
  expect(within(usage).getByRole('heading').nextElementSibling).toHaveTextContent(/^0 runs, 0 s, 0 in ?0 out$/)
  expect(screen.getByText('No usage yet.')).toBeInTheDocument()
})

test('the Files card sits last, below Usage', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview({ files: [{ id: 1, path: 'scn/a.ks.scn', lines: 4, done: 2, triage: 0 }] }))
  renderPage()
  const files = await screen.findByRole('region', { name: 'Files' })
  const usage = screen.getByRole('region', { name: 'Usage' })
  expect(usage.nextElementSibling).toBe(files)
  expect(files.nextElementSibling).toBeNull()
  expect(screen.getByText('scn/a.ks.scn')).toBeInTheDocument()
})
