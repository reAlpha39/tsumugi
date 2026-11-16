import { act, fireEvent, render, screen } from '@testing-library/react'
import { ProjectSearch } from './ProjectSearch'

afterEach(() => vi.useRealTimers())

test('a trailing space survives the pause that commits the search', async () => {
  vi.useFakeTimers()
  const onCommit = vi.fn()
  const { rerender } = render(<ProjectSearch value="" onCommit={onCommit} />)
  const box = screen.getByRole('searchbox', { name: 'Search all scenes' })
  fireEvent.change(box, { target: { value: 'little ' } })
  await act(async () => { await vi.advanceTimersByTimeAsync(300) })
  expect(onCommit).toHaveBeenCalledWith('little')
  rerender(<ProjectSearch value="little" onCommit={onCommit} />)
  expect(box).toHaveValue('little ')
})

test('a search cleared elsewhere empties the box', () => {
  const { rerender } = render(<ProjectSearch value="当主" onCommit={() => {}} />)
  rerender(<ProjectSearch value="" onCommit={() => {}} />)
  expect(screen.getByRole('searchbox', { name: 'Search all scenes' })).toHaveValue('')
})

test('Esc clears the box and commits an empty search', () => {
  const onCommit = vi.fn()
  render(<ProjectSearch value="当主" onCommit={onCommit} />)
  fireEvent.keyDown(screen.getByRole('searchbox', { name: 'Search all scenes' }), { key: 'Escape' })
  expect(onCommit).toHaveBeenCalledWith('')
})
