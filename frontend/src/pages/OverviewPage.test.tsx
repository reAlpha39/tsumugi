import { render, screen } from '@testing-library/react'
import * as api from '../services/api'
import { overview } from '../test/factories'
import { OverviewPage } from './OverviewPage'

test('shows the title and the Progress card once loaded', async () => {
  vi.spyOn(api, 'getOverview').mockResolvedValue(overview())
  render(<OverviewPage slug="s" />)
  expect(await screen.findByRole('heading', { level: 2, name: 'Overview' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 3, name: 'Progress' })).toBeInTheDocument()
  expect(screen.getByText('8 of 10 lines')).toBeInTheDocument()
})

test('renders nothing while loading', () => {
  vi.spyOn(api, 'getOverview').mockReturnValue(new Promise(() => {}))
  const { container } = render(<OverviewPage slug="s" />)
  expect(container).toBeEmptyDOMElement()
})

test('the page shows an error line when the first load fails', async () => {
  vi.spyOn(api, 'getOverview').mockRejectedValue(new Error('offline'))
  render(<OverviewPage slug="s" />)
  expect(await screen.findByText('Could not load the overview.')).toHaveClass('text-crimson')
})
