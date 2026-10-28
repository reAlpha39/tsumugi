import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { TryCard } from './TryCard'
import { initialStage } from './studioState'

const state = initialStage({ system: 'saved', user: '' })
const props = { state, runners: ['runner'], runner: 'runner', onRunner: vi.fn(), onIds: vi.fn(), onRandom: vi.fn(), onRun: vi.fn(), onStop: vi.fn(), running: false, stopping: false, error: null }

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
