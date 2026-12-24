import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { TryCard } from './TryCard'
import { initialStage } from './studioState'

const state = initialStage({ system: 'saved', user: '' })
const props = { state, runners: [{ name: 'runner', type: 'api' as const }], runner: 'runner', onRunner: vi.fn(), onIds: vi.fn(), onRandom: vi.fn(), onRun: vi.fn(), onStop: vi.fn(), running: false, stopping: false, error: null }

function groups(select: HTMLElement): [string, (string | null)[]][] {
  return [...select.querySelectorAll('optgroup')].map((g) => [
    g.label,
    [...g.querySelectorAll('option')].map((o) => o.textContent),
  ])
}

test('groups runners by type', () => {
  render(<TryCard {...props} runners={[{ name: 'b', type: 'api' }, { name: 'a', type: 'agy' }]} runner="b" />)
  expect(groups(screen.getByLabelText('Runner'))).toEqual([['AGY', ['a']], ['API', ['b']]])
})

test('tags the chosen runner', () => {
  render(<TryCard {...props} runners={[{ name: 'b', type: 'api' }, { name: 'a', type: 'agy' }]} runner="b" />)
  expect(screen.getByLabelText('Runner')).toHaveAccessibleDescription('API')
})

test('validates bad words and too many ids', () => {
  const { rerender } = render(<TryCard {...props} state={{ ...state, idsText: '#1 foo' }} />)
  expect(screen.getByText(/foo/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Run' })).toBeDisabled()
  rerender(<TryCard {...props} state={{ ...state, idsText: Array.from({ length: 21 }, (_, i) => i + 1).join(' ') }} />)
  expect(screen.getByText('At most 20 lines')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Run' })).toBeDisabled()
})

test('offers random lines and starts a comparison for an edit', async () => {
  render(<TryCard {...props} state={{ ...state, idsText: '1', edit: { system: 'edit', user: '' } }} />)
  await userEvent.click(screen.getByRole('button', { name: 'Random lines' }))
  await userEvent.click(screen.getByRole('button', { name: 'Run both' }))
  expect(props.onRandom).toHaveBeenCalled()
  expect(props.onRun).toHaveBeenCalled()
})

test('is a card with a primary Run button, secondary buttons and the shared control styles', () => {
  const { container } = render(<TryCard {...props} state={{ ...state, idsText: '1' }} error="Could not start try." />)
  expect(container.firstElementChild).toHaveClass('bg-surface', 'rounded-card')
  expect(screen.getByRole('heading', { name: 'Try it' })).toHaveClass('text-pane')
  expect(screen.getByRole('button', { name: 'Run' })).toHaveClass('bg-indigo-solid')
  expect(screen.getByRole('button', { name: 'Random lines' })).not.toHaveClass('bg-indigo-solid')
  expect(screen.getByLabelText('Lines to try')).toHaveClass('h-8', 'bg-input')
  expect(screen.getByLabelText('Runner')).toHaveClass('h-8', 'bg-input')
  expect(screen.getByRole('alert')).toHaveTextContent('Could not start try.')
})

test('the Stop button is secondary while a try runs', () => {
  render(<TryCard {...props} running />)
  expect(screen.getByRole('button', { name: 'Stop' })).not.toHaveClass('bg-indigo-solid')
})
