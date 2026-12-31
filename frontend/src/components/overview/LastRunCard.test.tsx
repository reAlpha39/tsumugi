import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { OverviewRun } from '../../types'
import { LastRunCard } from './LastRunCard'

const run = (over: Partial<OverviewRun> = {}): OverviewRun => ({
  id: 12,
  status: 'done',
  pausing: false,
  created_at: '2026-10-30T10:00:00Z',
  started_at: '2026-10-30T10:00:00Z',
  finished_at: '2026-10-30T10:02:05Z',
  lines: 240,
  tokens_in: 12_500,
  tokens_out: 3_400,
  ...over,
})
const renderCard = (r: OverviewRun | null) =>
  render(
    <MemoryRouter>
      <LastRunCard slug="s" run={r} />
    </MemoryRouter>,
  )

test('last run shows its number, status pill, duration, lines and tokens', () => {
  renderCard(run())
  expect(screen.getByRole('heading', { level: 2, name: 'Last run' })).toBeInTheDocument()
  expect(screen.getByText('Run 12')).toBeInTheDocument()
  expect(screen.getByText('Finished')).toBeInTheDocument()
  expect(screen.getByText(/2 min 5 s/)).toBeInTheDocument()
  expect(screen.getByText('240 lines')).toBeInTheDocument()
  expect(screen.getByTitle('Input tokens')).toHaveTextContent('12.5k in')
  expect(screen.getByTitle('Output tokens')).toHaveTextContent('3.4k out')
  expect(screen.getByRole('link', { name: 'Pipeline' })).toHaveAttribute('href', '/p/s/pipeline')
  expect(screen.getByRole('link', { name: 'Logs' })).toHaveAttribute('href', '/p/s/logs')
})

test('a live run has no duration yet and a null token count reads as a dash', () => {
  renderCard(run({ status: 'running', finished_at: null, tokens_in: null, tokens_out: null }))
  expect(screen.getByText('Running')).toBeInTheDocument()
  expect(screen.queryByText(/ min | s$/)).not.toBeInTheDocument()
  expect(screen.getByText('–')).toBeInTheDocument()
  expect(screen.queryByTitle('Input tokens')).not.toBeInTheDocument()
})

test('a paused run whose last calls still run reads Pausing', () => {
  renderCard(run({ status: 'paused', pausing: true, finished_at: null }))
  expect(screen.getByText('Pausing')).toBeInTheDocument()
})

test('no run reads No runs yet, and the card holds no Reference figures', () => {
  renderCard(null)
  expect(screen.getByText('No runs yet.')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Logs' })).not.toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Reference' })).toBeNull()
})
