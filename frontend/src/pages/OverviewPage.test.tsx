import { render, screen } from '@testing-library/react'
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
  expect(await screen.findByRole('heading', { level: 2, name: 'Overview' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 3, name: 'Progress' })).toBeInTheDocument()
  expect(screen.getByText('8 of 10 lines')).toBeInTheDocument()
})

test('renders nothing while loading', () => {
  vi.spyOn(api, 'getOverview').mockReturnValue(new Promise(() => {}))
  const { container } = renderPage()
  expect(container).toBeEmptyDOMElement()
})

test('the page shows an error line when the first load fails', async () => {
  vi.spyOn(api, 'getOverview').mockRejectedValue(new Error('offline'))
  renderPage()
  expect(await screen.findByText('Could not load the overview.')).toHaveClass('text-crimson')
})

test('the page shows both cards in a container-query grid', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview({ waiting: [{ kind: 'triage', count: 2, reason: null }] }))
  renderPage()
  const waiting = await screen.findByRole('heading', { level: 3, name: 'Waiting for you' })
  const last = screen.getByRole('heading', { level: 3, name: 'Last run' })
  expect(waiting.closest('section')?.parentElement).toBe(last.closest('section')?.parentElement)
  expect(waiting.closest('section')?.parentElement?.className).toContain('@min-[860px]:grid-cols-2')
  expect(screen.getByText('No runs yet.')).toBeInTheDocument()
})

test('the Usage card sits below the grid and shows the totals', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  renderPage()
  const usage = await screen.findByRole('heading', { level: 3, name: 'Usage' })
  const last = screen.getByRole('heading', { level: 3, name: 'Last run' })
  const grid = last.closest('section')?.parentElement as HTMLElement
  expect(grid.nextElementSibling).toBe(usage.closest('section'))
  expect(screen.getByText('0 runs, 0 s, 0 in, 0 out, not reported')).toBeInTheDocument()
  expect(screen.getByText('No usage yet.')).toBeInTheDocument()
})

test('the Files card sits last, below Usage', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview({ files: [{ id: 1, path: 'scn/a.ks.scn', lines: 4, done: 2, triage: 0 }] }))
  renderPage()
  const files = await screen.findByRole('heading', { level: 3, name: 'Files' })
  const usage = screen.getByRole('heading', { level: 3, name: 'Usage' })
  expect(usage.closest('section')?.nextElementSibling).toBe(files.closest('section'))
  expect(files.closest('section')?.nextElementSibling).toBeNull()
  expect(screen.getByText('scn/a.ks.scn')).toBeInTheDocument()
})
