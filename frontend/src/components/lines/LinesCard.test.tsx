import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { vi, test, expect, beforeEach } from 'vitest'
import { LinesCard } from './LinesCard'
import { getLineCounts } from '../../services/api'

vi.mock('../../services/api', () => ({ getLineCounts: vi.fn() }))
const counts = { total: 10, status: { drafted: 3, accepted: 7, orphaned: 2 }, qc: { warning: 1, error: 2 }, agent: 1, files: {} }
const scope = { fileId: 4, q: '', narrowId: null }
beforeEach(() => vi.mocked(getLineCounts).mockResolvedValue(counts))
function card(s = scope) {
  return <LinesCard slug="game" scope={s} title="Scene" subtitle="7 accepted" onClearSearch={vi.fn()}>{(filters, report) => <><output data-testid="filters">{JSON.stringify(filters)}</output><button onClick={() => report(0)}>Report empty</button><button onClick={() => report(1)}>Report one</button></>}</LinesCard>
}
test('counts, combined filters, toggle, and actual filtered total', async () => {
  render(card())
  expect(await screen.findByRole('button', { name: 'Drafted 3' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Untranslated 0' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Drafted 3' }))
  fireEvent.click(screen.getByRole('button', { name: 'Errors 2' }))
  expect(screen.getByTestId('filters')).toHaveTextContent('"status":"drafted"')
  expect(screen.getByTestId('filters')).toHaveTextContent('"qc":"error"')
  expect(screen.getByTestId('filters')).toHaveTextContent('"file_id":4')
  fireEvent.click(screen.getByText('Report empty'))
  expect(screen.getByText('Showing 0 of 10 lines')).toBeInTheDocument()
  expect(screen.getByText(/clear a filter/i)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Drafted 3' }))
  expect(screen.getByTestId('filters')).not.toHaveTextContent('drafted')
})
test('orphan count, search, and scope reset', async () => {
  const { rerender } = render(card())
  fireEvent.click(await screen.findByRole('button', { name: 'Orphaned 2' }))
  fireEvent.click(screen.getByText('Report one'))
  expect(screen.getByText('Showing 1 of 2 lines')).toBeInTheDocument()
  vi.mocked(getLineCounts).mockResolvedValueOnce({ ...counts, status: { ...counts.status, orphaned: 0 } })
  rerender(card({ fileId: null, q: '猫', narrowId: 8 }))
  await waitFor(() => expect(getLineCounts).toHaveBeenLastCalledWith('game', { file_id: 8, q: '猫' }))
  await waitFor(() => expect(screen.queryByRole('button', { name: /Orphaned/ })).not.toBeInTheDocument())
  expect(screen.getByTestId('filters')).not.toHaveTextContent('orphaned')
  expect(screen.getByRole('button', { name: 'Clear search' })).toBeInTheDocument()
})
test('ignores stale counts and stale total callbacks', async () => {
  let resolveOld!: (value: typeof counts) => void
  vi.mocked(getLineCounts).mockReturnValueOnce(new Promise(resolve => { resolveOld = resolve }))
  const callbacks: Array<(n: number) => void> = []
  const view = (fileId: number) => <LinesCard slug="game" scope={{ ...scope, fileId }} title="Scene" subtitle="" onClearSearch={vi.fn()}>{(_filters, report) => { callbacks.push(report); return null }}</LinesCard>
  const { rerender } = render(view(4))
  const old = callbacks.at(-1)!
  rerender(view(5))
  await screen.findByRole('button', { name: 'Drafted 3' })
  old(99)
  resolveOld({ ...counts, total: 99 })
  await waitFor(() => expect(screen.queryByText(/99/)).not.toBeInTheDocument())
  expect(screen.getByText(/Loading line count/)).toBeInTheDocument()
})

test('returning to a previous scope does not restore its filters or counts', async () => {
  let resolveB!: (value: typeof counts) => void
  let resolveA!: (value: typeof counts) => void
  vi.mocked(getLineCounts).mockResolvedValueOnce(counts)
    .mockReturnValueOnce(new Promise(resolve => { resolveB = resolve }))
    .mockReturnValueOnce(new Promise(resolve => { resolveA = resolve }))
  const { rerender } = render(card())
  fireEvent.click(await screen.findByRole('button', { name: 'Drafted 3' }))
  fireEvent.click(screen.getByRole('button', { name: 'Errors 2' }))
  rerender(card({ ...scope, fileId: 5 }))
  rerender(card())
  expect(screen.getByTestId('filters')).not.toHaveTextContent('drafted')
  expect(screen.getByTestId('filters')).not.toHaveTextContent('error')
  expect(screen.queryByRole('button', { name: 'Drafted 3' })).not.toBeInTheDocument()
  expect(screen.getByText('Loading filter counts…')).toBeInTheDocument()
  resolveB({ ...counts, total: 99 })
  resolveA({ ...counts, total: 20, status: { ...counts.status, drafted: 4 } })
  expect(await screen.findByRole('button', { name: 'Drafted 4' })).toBeInTheDocument()
})

test('a new refresh key reads the counts again and keeps the chips', async () => {
  const view = (refreshKey: number) => <LinesCard slug="game" scope={scope} title="Scene" subtitle="" refreshKey={refreshKey} onClearSearch={vi.fn()}>{(filters) => <output data-testid="filters">{JSON.stringify(filters)}</output>}</LinesCard>
  const { rerender } = render(view(0))
  fireEvent.click(await screen.findByRole('button', { name: 'Drafted 3' }))
  vi.mocked(getLineCounts).mockResolvedValueOnce({ ...counts, status: { ...counts.status, drafted: 2 } })
  rerender(view(1))
  expect(await screen.findByRole('button', { name: 'Drafted 2' })).toBeInTheDocument()
  expect(getLineCounts).toHaveBeenCalledTimes(2)
  expect(screen.getByTestId('filters')).toHaveTextContent('"status":"drafted"')
})
