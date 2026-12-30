import { fireEvent, render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import type { FileOut } from '../../types'
import { SceneList } from './SceneList'

const files: FileOut[] = [
  { id: 2, relative_path: 'z/Second.ks', lines: 0, by_status: {}, triage: 0 },
  { id: 1, relative_path: 'a/First.ks', lines: 126, by_status: { accepted: 104, drafted: 14 }, triage: 3 },
  { id: 3, relative_path: 'b/Third.ks', lines: 10, by_status: {}, triage: 0 },
]
const props = { files, failed: false, selectedId: null, matches: null, narrowId: null, onSelect: vi.fn(), onNarrow: vi.fn() }

test('shows progress and Triage count', () => {
  render(<SceneList {...props} />)
  expect(screen.getByText('104 accepted, 14 drafted of 126')).toBeInTheDocument()
  expect(screen.getByTitle('3 in Triage')).toHaveTextContent('3')
})

test('says it is loading only when the wait is long', () => {
  render(<SceneList {...props} files={null} />)
  expect(screen.getByText('Loading scenes…')).toHaveClass('shown-late')
})

test('find a scene filters paths case-insensitively', () => {
  render(<SceneList {...props} />)
  fireEvent.change(screen.getByPlaceholderText('Find a scene'), { target: { value: 'FIRST' } })
  expect(screen.getByText('a/First.ks')).toBeInTheDocument()
  expect(screen.queryByText('z/Second.ks')).not.toBeInTheDocument()
  expect(screen.getByText('1 of 3 scenes')).toBeInTheDocument()
})

test('clicking a scene selects it', () => {
  const onSelect = vi.fn()
  render(<SceneList {...props} selectedId={1} onSelect={onSelect} />)
  const scene = screen.getByRole('button', { name: /a\/First.ks/ })
  expect(scene).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(scene)
  expect(onSelect).toHaveBeenCalledWith(1)
})

test('search shows global counts when narrowed and filtered', () => {
  render(<SceneList {...props} matches={{ '1': 2, '3': 1 }} narrowId={1} />)
  expect(screen.getByRole('button', { name: /All matching scenes/ })).toHaveTextContent('3')
  expect(screen.getByText('2 matches')).toBeInTheDocument()
  expect(screen.getByText('1 match')).toBeInTheDocument()
  expect(screen.queryByText('z/Second.ks')).not.toBeInTheDocument()
  fireEvent.change(screen.getByPlaceholderText('Find a scene'), { target: { value: 'first' } })
  expect(screen.getByText('2 of 3 scenes match')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /All matching scenes/ })).toHaveTextContent('3')
})

test('search narrows and widens via the selected scene or all scenes', () => {
  const onNarrow = vi.fn()
  const { rerender } = render(<SceneList {...props} matches={{ '1': 2, '3': 1 }} onNarrow={onNarrow} />)
  fireEvent.click(screen.getByRole('button', { name: /a\/First.ks/ }))
  expect(onNarrow).toHaveBeenLastCalledWith(1)
  rerender(<SceneList {...props} matches={{ '1': 2, '3': 1 }} narrowId={1} onNarrow={onNarrow} />)
  fireEvent.click(screen.getByRole('button', { name: /a\/First.ks/ }))
  expect(onNarrow).toHaveBeenLastCalledWith(null)
  fireEvent.click(screen.getByRole('button', { name: /All matching scenes/ }))
  expect(onNarrow).toHaveBeenLastCalledWith(null)
})

test('loading, failure and empty lists are safe', () => {
  const { rerender, container } = render(<SceneList {...props} files={null} />)
  expect(screen.getByText(/loading scenes/i)).toBeInTheDocument()
  rerender(<SceneList {...props} files={null} failed />)
  expect(screen.getByText('Could not load the scenes.')).toBeInTheDocument()
  rerender(<SceneList {...props} files={[]} />)
  expect(screen.getByText('0 of 0 scenes')).toBeInTheDocument()
  rerender(<SceneList {...props} files={[files[0]]} />)
  expect(screen.getByText('z/Second.ks')).toBeInTheDocument()
  expect(container.innerHTML).not.toMatch(/NaN|Infinity/)
})

test('the selected scene scrolls into view when it changes, not on every render', () => {
  const scroll = vi.fn()
  Element.prototype.scrollIntoView = scroll
  const { rerender } = render(<SceneList {...props} selectedId={3} />)
  expect(scroll).toHaveBeenCalledTimes(1)
  expect(scroll.mock.contexts[0]).toHaveTextContent('b/Third.ks')
  rerender(<SceneList {...props} selectedId={3} />)
  expect(scroll).toHaveBeenCalledTimes(1)
  rerender(<SceneList {...props} selectedId={2} />)
  expect(scroll).toHaveBeenCalledTimes(2)
  expect(scroll.mock.contexts[1]).toHaveTextContent('z/Second.ks')
})
